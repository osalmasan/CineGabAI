"""Private, repeatable Fusion control edits on an authorized isolated timeline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import re
import subprocess
import sys
import time

from resolve_guard import live_access
import memory_watchdog
from exposure_monitor import require_clean
import resolve_edition as editions
from travel_agent import save

# Only static, local controls. Tracking changes need an explicit solve and full review.
RECIPES = {
    "softness": ("Blur", "XBlurSize", 0, 100),
    "title-size": ("TextPlus", "Size", .001, 2),
    "overlay": ("SurfaceTracker", "OverlayOpacity", 0, 1),
    "blend": ("Merge", "Blend", 0, 1),
    "zoom": ("Transform", "Size", .01, 10),
}


def workers(cores, available_gib, interactive):
    return 2 if cores >= 4 and available_gib >= 4 and not interactive else 1


def memory_gib():
    try:
        import psutil
        return psutil.virtual_memory().available / 2**30
    except ImportError:
        try:
            if sys.platform == 'darwin':
                vm = subprocess.check_output(['/usr/bin/vm_stat'], text=True, timeout=2)
                page = int(re.search(r'page size of (\d+)', vm)[1])
                pages = re.findall(r'Pages (?:free|inactive):\s+(\d+)', vm)
                return sum(map(int, pages))*page / 2**30
            return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 2**30
        except (OSError, ValueError, AttributeError, TypeError, subprocess.SubprocessError):
            return 0  # Unknown host budget: serialize.


def plan(clips, changes, frames, mode, handles):
    if mode not in ('draft', 'review', 'delivery') or not changes or type(handles) is not int or handles < 0:
        raise ValueError("Invalid iteration")
    spans = []
    for row in changes:
        index = row['index']
        if type(index) is not int or not 0 <= index < len(clips):
            raise ValueError("Invalid video clip index")
        a, b = clips[index]
        if not 0 <= a < b <= frames:
            raise ValueError("Clip outside timeline")
        spans.append((a, b))
    if mode == 'delivery' or any(c.get('temporal') for c in changes):
        return 0, frames
    return max(0, min(a for a, b in spans)-handles), min(frames, max(b for a, b in spans)+handles)


def signature(state, files):
    deps = []
    for path in files:
        path = Path(path).resolve(strict=True)
        s = path.stat()
        deps.append((str(path), s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns))
    data = json.dumps([state, deps], sort_keys=True, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def resume(record, key):
    if record.get('key') != key or record.get('phase') not in ('rendering', 'checking', 'verified'):
        raise RuntimeError("Uncertain or changed edit. Inspect the copy before a new run")
    return record['phase']


def batch(items, changes):
    """Validate the whole batch first. Never overwrite a spline or expression."""
    tasks = []
    seen = set()
    for row in changes:
        kind, port, lo, hi = RECIPES[row['recipe']]
        if kind == 'SurfaceTracker' and editions.current().choose('surface') != 'surface':
            raise ValueError('SurfaceTracker unavailable. Rebuild with a compatible track first.')
        value = row['value']
        identity = row['index'], row['tool'], port
        if identity in seen or not math.isfinite(value) or not lo <= value <= hi:
            raise ValueError("Duplicate or invalid control")
        seen.add(identity)
        comp = items[row['index']].GetFusionCompByIndex(1)
        node = comp.FindTool(row['tool']) if comp else None
        if not node or node.ID != kind or node.GetAttrs()['TOOLB_Locked']:
            raise ValueError("Wrong or locked native control")
        if node[port].GetConnectedOutput() or node[port].GetExpression():
            raise ValueError("Animated control requires explicit keyframe editing")
        old = node.GetInput(port, 0)
        if not isinstance(old, (int, float)):
            raise ValueError("Missing static control")
        tasks.append((node, port, old, value))
    return tasks


def write(tasks, guard):
    for node, port, old, value in tasks:
        guard()
        if node.GetInput(port, 0) != old:
            raise RuntimeError("Control changed")
        if old != value and not node.SetInput(port, value, 0):
            raise RuntimeError("Native write rejected")
        if not math.isclose(node.GetInput(port, 0), value, abs_tol=1e-6):
            raise RuntimeError("Native readback failed")


def preview_size(width, height, mode, low_memory):
    if mode != 'draft':
        return width, height
    scale = min(1, (540 if low_memory else 720)/height)
    return tuple(max(2, 2*round(v*scale/2)) for v in (width, height))


def alignment(items, expected):
    """Check offsets recorded on the reference before project import or duplication."""
    if len(items) != len(expected):
        raise ValueError("Unexpected clip count")
    actual = []
    for item in items:
        node = item.GetFusionCompByIndex(1).FindTool('MediaIn1') if item.GetFusionCompCount() else None
        actual.append(node.GetInput('GlobalIn', 0)-node.GetInput('ClipTimeStart', 0)
                      if node else None)
    if actual != expected:
        raise ValueError(f"Fusion source offset differs from reference: {actual}")
    return actual


def snapshot(timeline):
    """Read the timeline once per batch, including media and edit boundaries."""
    origin = timeline.GetStartFrame()
    items, rows, sources = [], [], set()
    for kind in ('video', 'audio'):
        for track in range(1, timeline.GetTrackCount(kind)+1):
            enabled = timeline.GetIsTrackEnabled(kind, track)
            for item in timeline.GetItemListInTrack(kind, track) or []:
                media = item.GetMediaPoolItem()
                path = media and media.GetClipProperty('File Path')
                if path:
                    sources.add(path)
                rows.append([kind, track, enabled, item.GetUniqueId(), item.GetClipEnabled(),
                             item.GetStart()-origin, item.GetEnd()-origin, item.GetSourceStartFrame(),
                             item.GetFusionCompCount(), path])
                if kind == 'video' and track == 1:
                    items.append(item)
    return items, rows, sorted(sources)


def evidence_files(spec):
    files = [Path(spec['master'])]
    if spec.get('manifest'):
        path = Path(spec['manifest'])
        data = json.loads(path.read_text())
        files.extend([path, path.parent/data['clean']])
        files.extend(path.parent/name for shot in data['shots'] if shot['kind'] == 'mask'
                     for name in shot['samples'])
    return files


def inspect_output(out, spec, fps, frames, span, size, parallel):
    import av
    from playback import verify
    from tracking_qc import verify_tracking
    start, stop = span
    with av.open(str(out)) as movie:
        v = movie.streams.video[0]
        if (v.cctx.width, v.cctx.height) != size:
            raise ValueError("Unexpected preview dimensions")
    def playback():
        return verify(out, fps, stop-start, spec['master'], start,
                      picture_only=spec.get('picture_only', False))
    def tracking():
        if spec['mode'] == 'draft' or not spec.get('manifest'):
            return []
        return verify_tracking(out, fps, frames, spec['manifest'],
                               interval=None if span == (0, frames) else span)
    if parallel:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(playback)
            scores = tracking()
            report = future.result()
    else:
        report, scores = playback(), tracking()
    report['tracking'] = scores
    if spec.get('effect_controls'):
        from playback import effect_reference
        report['effects'] = []
        for control in spec['effect_controls']:
            left, right = control['start'], control['end']
            if not 0 <= left < right <= frames:
                raise ValueError('Invalid effect control interval')
            first, last = max(start, left), min(stop, right)
            if first >= last:
                continue
            result = effect_reference(
                out, control['path'], fps, first-start,
                control['reference_start']+first-left, last-first,
                tolerance=control.get('tolerance', 0))
            report['effects'].append(dict(result, span=[first,last]))
    return report


@memory_watchdog.monitored
def _iterate(resolve, spec, folder, checkpoint):
    """One guarded operation on an existing working copy. All ranges are half-open."""
    start_time = time.monotonic()
    folder = Path(folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    state = folder/'checkpoint.json'
    record = json.loads(state.read_text()) if state.exists() else {}
    out = folder/'preview.mov'
    pm = resolve.GetProjectManager()
    project = pm.GetCurrentProject()
    timeline = project.GetCurrentTimeline()
    initial_page = resolve.GetCurrentPage()
    initial_tc = timeline.GetCurrentTimecode()
    mode = spec['mode']
    changes = spec['changes']
    timeout = spec.get('timeout', 300)
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Invalid timeout")
    if not spec.get('revision') or spec.get('isolated') is not True:
        raise ValueError("Confirm an isolated copy and unique edit revision")
    if spec.get('tracked', True) and not spec.get('manifest'):
        raise ValueError("Missing tracking evidence")
    if project.GetCurrentRenderFormatAndCodec()['format'] != 'mov':
        raise ValueError("Select an approved single-clip MOV preset first")
    if project.GetCurrentRenderMode() != 1:
        raise ValueError("Single clip mode required")

    def guard():
        checkpoint()
        if (folder/'PAUSE').exists():
            raise RuntimeError("Paused. Inspect the active job before resuming")
        if (pm.GetCurrentProject().GetUniqueId() != spec['project'] or
                project.GetCurrentTimeline().GetUniqueId() != spec['timeline']):
            raise RuntimeError("User switched project or timeline")

    guard()
    if project.IsRenderingInProgress() and record.get('phase') != 'rendering':
        raise RuntimeError("Busy renderer")
    if (not record and out.exists()) or shutil.disk_usage(folder).free < 2**30:
        raise ValueError("Choose an unused folder with sufficient space")
    origin = timeline.GetStartFrame()
    frames = timeline.GetEndFrame()-origin
    fps = Fraction(str(timeline.GetSetting('timelineFrameRate')))
    items, rows, sources = snapshot(timeline)
    offsets = alignment(items, spec['offsets'])
    clips = [(x.GetStart()-origin, x.GetEnd()-origin) for x in items]
    span = plan(clips, changes, frames, mode, spec.get('handles', 4))
    free = memory_gib()
    parallel = workers(os.cpu_count() or 1, free, spec.get('interactive', False)) > 1
    size = preview_size(*(int(timeline.GetSetting('timelineResolution'+k)) for k in ('Width','Height')),
                        mode, free < 4 or spec.get('interactive', False))
    context = [spec, rows, offsets, frames, str(fps), size, project.GetCurrentRenderFormatAndCodec()]
    files = sources + evidence_files(spec)
    key = signature(context, files)
    tasks = batch(items, changes)
    if record:
        phase = resume(record, key)
        if any(not math.isclose(old, value, abs_tol=1e-6) for _, _, old, value in tasks):
            raise RuntimeError("Previously written value changed")
        if phase == 'verified':
            if mode == 'delivery':
                raise ValueError("Always use a new directory for full delivery")
            with out.open('rb') as handle:
                if hashlib.file_digest(handle, 'sha256').hexdigest() != record['proof']['sha256']:
                    raise RuntimeError("Changed preview")
            return dict(record, cache_hit=True, elapsed=time.monotonic()-start_time)
    else:
        record = dict(phase='writing', key=key, span=span, size=size, changes=changes,
                      old=[x[2] for x in tasks], view=[initial_page, initial_tc],
                      parallel=parallel, cache_hit=False)
        save(state, record)
        write(tasks, guard)
        guard()
        first, stop = span
        settings = dict(SelectAllFrames=span == (0, frames), TargetDir=str(folder),
                        CustomName=out.stem, ExportVideo=True,
                        ExportAudio=not spec.get('picture_only'), FormatWidth=size[0],
                        FormatHeight=size[1], FrameRate=float(fps))
        if not settings['SelectAllFrames']:
            settings.update(MarkIn=origin+first, MarkOut=origin+stop-1)
        if not project.SetRenderSettings(settings):
            raise RuntimeError("Preview settings rejected")
        require_clean(timeline)
        job = project.AddRenderJob()
        if not job:
            raise RuntimeError("Could not create render job")
        record.update(job=job, phase='queued', setup=time.monotonic()-start_time)
        save(state, record)
        guard()
        if not project.StartRendering(job):
            raise RuntimeError("Could not start own render")
        record.update(phase='rendering')
        save(state, record)
    polls = 0
    if record['phase'] == 'rendering':
        while project.IsRenderingInProgress():
            if time.monotonic()-start_time > timeout:
                raise TimeoutError("Check job status before resuming")
            if polls % 10 == 0:
                guard()
            polls += 1
            time.sleep(.5 if spec.get('interactive') else .2)
        guard()
        status = project.GetRenderJobStatus(record['job'])
        if status['JobStatus'] != 'Complete':
            raise RuntimeError("Incomplete render. Inspect before retry")
        record.update(phase='checking', polls=polls, render_ms=status.get('TimeTakenToRenderInMs'))
        save(state, record)
    # Resolve may switch to Deliver after starting the job. Leave other navigation alone.
    if (record['view'][0] == 'edit' and resolve.GetCurrentPage() == 'deliver'
            and timeline.GetCurrentTimecode() == record['view'][1]):
        guard()
        resolve.OpenPage('edit')
    rendered = time.monotonic()
    report = inspect_output(out, spec, fps, frames, span, size, parallel)
    guard()
    current, updated, paths = snapshot(timeline)
    if (updated != rows or sources != paths or alignment(current, offsets) != offsets
            or signature(context, files) != key):
        raise RuntimeError("Inputs changed during iteration")
    if any(not math.isclose(n.GetInput(k, 0), v, abs_tol=1e-6) for n, k, _, v in tasks):
        raise RuntimeError("Edited control changed")
    record.update(phase='verified', proof=report, qc=time.monotonic()-rendered,
                  elapsed=time.monotonic()-start_time)
    save(state, record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--apply', required=True, action='store_true',
                        help='Authorize changes to the specified isolated copy')
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    import DaVinciResolveScript as ds
    with live_access('Isolated Fusion iteration', write=True) as checkpoint:
        resolve = ds.scriptapp('Resolve')
        with editions.detect(spec.get('edition'), resolve).active():
            result = _iterate(resolve, spec, args.folder, checkpoint)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
