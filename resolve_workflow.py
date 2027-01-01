"""Journal-backed revision batches for authorized Resolve working copies."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import time

from resolve_iteration import memory_gib, preview_size, signature, workers
from travel_agent import save
import resolve_edition as editions
import memory_watchdog
from exposure_monitor import require_clean

# Minimum temporal handles. The operator declares the full affected intervals.
ROUTES = {
    'title': ('local', 'TextPlus', 4),
    'transition': ('temporal', 'Edit or Fusion', 12),
    'face': ('local', 'Power Window', 4),
    'replacement': ('structural', 'source-linked edit', 12),
    'tracking': ('isolation', 'adaptive mask', 8),
    'sfx': ('audio', 'Fairlight', 8),
}
EFFECTS = {
    'point': ('tracked', 'Standard point tracker', 8),
    'intellitrack': ('tracked', 'IntelliTrack', 8),
    'magic_mask': ('tracked', 'Magic Mask', 8),
    'polygon': ('tracked', 'Animated Fusion Polygon', 8),
    'speed_warp': ('temporal', 'Speed Warp', 12),
    'transform_blur': ('temporal', 'Fusion Transform shutter blur', 12),
    'resolvefx_motion_blur': ('temporal', 'Resolve FX Motion Blur', 12),
    'temporal_nr': ('temporal', 'Temporal noise reduction', 8),
    'text': ('local', 'Keyframed TextPlus', 6),
    'window': ('local', 'Power Window', 4),
    'manual': ('manual', 'Review manually before applying', 12),
    'hyper_slide': ('temporal', 'Transform and TimeStretcher', 12),
    'zoom_push': ('temporal', 'Transform', 12),
    'scramble': ('temporal', 'TextScramble and TextPlus', 6),
    'flicker': ('temporal', 'Subject isolation and Merge', 4),
    'mosaic': ('layers', 'Edit transforms and Merge', 6),
    'planar': ('tracked', 'PlanarTracker and PlanarTransform', 8),
    'surface': ('tracked', 'SurfaceTracker', 8),
    'camera3d': ('tracked', 'CameraTracker and Renderer3D', 8),
    'speed_ramp': ('temporal', 'TimeStretcher and motion blur', 12),
    'combo': ('layers', 'Fusion, Color and Fairlight', 12),
}


ROUTES.update(EFFECTS)


def classify(kind, edition=None):
    if kind not in ROUTES:
        from transitions import recipe
        route=recipe(kind,edition or editions.current())
        return dict(classify(route['route'], edition), requested=kind)
    selected = ((edition or editions.current()).choose(kind)
                if kind in editions.FEATURES else kind)
    level, tool, handles = ROUTES[selected]
    return dict(complexity=level, tool=tool, handles=max(handles, ROUTES[kind][2]),
                requested=kind, selected=selected)


def shot_profile(shot):
    if shot.get('occlusion') or shot.get('deformation'):
        return 'complex'
    if shot.get('motion') in ('fast', 'moving') or shot.get('layers', 1) > 1:
        return 'moving'
    return 'simple'


def plan(job, *, edition=None):
    edition = edition or editions.current()
    free = memory_gib()
    schedule = _plan(job, free, edition)
    if len(job['changes']) > 1 and any(c['kind'] in EFFECTS for c in job['changes']):
        passes = effect_passes(job, free=free, edition=edition)
        if len(passes) > 1:
            schedule['passes'] = passes
    return schedule


def _plan(job, free, edition):
    mode = job.get('mode', 'review')
    total = job['frames']
    if (mode not in ('draft', 'review', 'delivery') or not job['changes']
            or type(total) is not int or total <= 0 or not job['id'] or not job['revision']):
        raise ValueError('Invalid revision')
    first, stop = total, 0
    actions = []
    affected = {}
    unknown = False
    for edit in job['changes']:
        a, b = edit['start'], edit['end']
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= total:
            raise ValueError('Invalid affected interval')
        route = classify(edit['kind'], edition)
        pad = max(route['handles'], edit.get('handles', 0))
        if type(pad) is not int:
            raise ValueError('Use whole frame handles')
        first, stop = min(first, a-pad), max(stop, b+pad)
        actions.append(route)
        links = edit.get('depends', [])
        if not isinstance(links, list) or not all(isinstance(k,str) and k for k in links):
            raise ValueError('Expected dependency names')
        if 'shots' in job:
            unresolved = set(links)
            for i, shot in enumerate(job['shots']):
                left, right = shot['start'], shot['end']
                if type(left) is not int or type(right) is not int or not 0 <= left < right <= total:
                    raise ValueError('Invalid shot footprint')
                shared = set(links).intersection(shot['dependencies'])
                if not shared:
                    continue
                unresolved -= shared
                affected[i] = dict(start=left, end=right, complexity=shot_profile(shot))
                first,stop = min(first,left-pad),max(stop,right+pad)
            unknown |= bool(unresolved) or not links
    full = unknown or mode == 'delivery' or job.get('uncertain') or any(
        c.get('global') or c.get('ripple') for c in job['changes'])
    interactive = job.get('interactive', mode == 'draft')
    size = preview_size(*job.get('size', [1920, 1080]), mode, free < 4 or interactive)
    return dict(mode=mode, span=[0,total] if full else [max(0,first),min(stop,total)],
                actions=actions, shots=list(affected.values()), uncertain=bool(unknown or job.get('uncertain')), size=list(size), available_gib=round(free,2),
                workers=workers(os.cpu_count() or 1, free, interactive))


def effect_passes(job, *, free=None, edition=None):
    """Keep gaps out of review, retaining each effect's handles and dependencies."""
    if not job['changes']:
        raise ValueError('No effects to verify')
    if free is None:
        free = memory_gib()
    passes = []
    for index, change in enumerate(job['changes']):
        schedule = _plan(dict(job, changes=[change]), free, edition)
        schedule['changes'] = [index]
        passes.append(schedule)
    merged = []
    for item in sorted(passes, key=lambda p: p['span']):
        if not merged or item['span'][0] > merged[-1]['span'][1]:
            merged.append(item)
            continue
        previous = merged[-1]
        previous['span'][1] = max(previous['span'][1], item['span'][1])
        for key in ('actions', 'changes', 'shots'):
            previous[key].extend(item[key])
        previous['uncertain'] |= item['uncertain']
    return merged


@contextmanager
def render_budget():
    """Use Qwen's existing process lock, never wait while holding Resolve."""
    from qwen_model import HOME
    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME/'inference.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Qwen is busy. Defer this batch until inference ends.') from None
        yield


def serialized(method):
    from functools import wraps

    @wraps(method)
    def invoke(self, *args, **kwargs):
        with (self.folder/'.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.path.exists() and json.loads(self.path.read_text()) != json.loads(json.dumps(self.state)):
                raise RuntimeError('Stale batch handle. Reopen the workflow')
            journal = self.folder/'journal.json'
            if journal.exists() and method.__name__ == 'run':
                state = json.loads(journal.read_text())
                if (state['phase'] not in ('edit','finish') or self.checkpoint != len(state['log'])
                        or (self.folder/'recovering.json').exists()):
                    raise RuntimeError('Stale journal. Reopen the workflow')
            return method(self, *args, **kwargs)
    return invoke


class Workflow:
    def __init__(self, directory, project, timeline, *, edition=None, audit=None):
        self.audit = audit
        self.edition = edition or editions.current()
        self.folder = Path(directory)
        self.folder.mkdir(parents=True, exist_ok=True)
        journal = self.folder/'journal.json'
        self.checkpoint = len(json.loads(journal.read_text())['log']) if journal.exists() else None
        self.path = self.folder/'adaptive.json'
        self.identity = [project,timeline]
        self.state = json.loads(self.path.read_text()) if self.path.exists() else dict(
            identity=self.identity, batches={}, artifacts={}, analysis={}, hits=0, misses=0)
        if not project or not timeline or self.state['identity'] != self.identity:
            raise ValueError('Journal belongs to a different working copy')

    @serialized
    def analysis(self, source, version, compute):
        key = signature(version, [source])
        cache = self.state['analysis']
        if key not in cache:
            value = compute()
            if signature(version, [source]) != key:
                raise RuntimeError('Source changed during analysis')
            cache[key] = value
            self.state['misses'] += 1
        else:
            self.state['hits'] += 1
        save(self.path, self.state)
        return cache[key]

    @serialized
    def remember(self, name, dependencies, evidence=None):
        self.state['artifacts'][name] = dict(deps=list(dependencies), evidence=evidence)
        save(self.path, self.state)

    @serialized
    def invalidate(self, changed):
        removed = self._invalidate(changed)
        save(self.path, self.state)
        return removed

    def _invalidate(self, changed):
        dirty = set(changed)
        artifacts = self.state['artifacts']
        removed = []
        while True:
            affected = [k for k,v in artifacts.items() if k in dirty or dirty.intersection(v['deps'])]
            if not affected:
                break
            for key in affected:
                del artifacts[key]
            dirty.update(affected)
            removed.extend(affected)
        return sorted(removed)

    @serialized
    def reconcile(self, batch, snapshot, guard, evidence):
        """Archive an uncertain write only after an operator confirms restoration."""
        guard()
        entry = self.state['batches'][batch]
        if entry['phase'] not in ('writing','checking') or not evidence.strip() or entry['pre'] != snapshot():
            raise RuntimeError('Restore and inspect the copy before reconciliation')
        guard()
        self.state.setdefault('recovery', []).append(dict(id=batch, entry=entry, note=evidence))
        del self.state['batches'][batch]
        save(self.path, self.state)

    @memory_watchdog.monitored
    @serialized
    def run(self, job, apply, verify, snapshot, guard, *, isolation=None):
        """One operator supplies native edits, fresh checks and state readback.

        An interruption before confirmed readback requires manual inspection.
        A failed check may resume only on an unchanged post-edit snapshot.
        """
        from roto import adaptive_isolation
        schedule = plan(job, edition=self.edition)
        changes = []
        for change, action in zip(job['changes'], schedule['actions'], strict=True):
            selected = action['selected']
            if selected == 'manual':
                raise ValueError(f"{change['kind']} requires manual review on this host")
            if selected != change['kind']:
                change = dict(change, kind=selected, fallback_for=change['kind'])
            changes.append(change)
        tracking = [x for x in job['changes'] if x['kind'] == 'tracking']
        if tracking and (len(tracking) != 1 or isolation is None):
            raise ValueError('Provide one isolated tracking shot and its native probe')
        identity = [job, self.edition.packet()]
        files = [*job.get('sources', []), *job.get('comps', [])]
        key = signature(identity, files)
        for path in job.get('comps', []):
            blocked = self.edition.inspect_comp(Path(path).read_text(encoding='utf8'))
            if blocked:
                raise ValueError(f'Rebuild incompatible Fusion dependencies before editing: {blocked}')
        batches = self.state['batches']
        entry = batches.get(job['id'])
        with self.edition.active(), render_budget():
            guard()
            if self.audit:
                self.audit()
                guard()
            if entry:
                if (entry['key'] != key or entry['phase'] != 'checking'
                        or snapshot() != entry['post']):
                    raise RuntimeError('Inspect changed or completed batch before retry')
                schedule = entry['plan']
            else:
                if any(v['phase'] != 'verified' for v in batches.values()):
                    raise RuntimeError('Resolve the open batch first')
                pre = snapshot()
                entry = dict(phase='writing', key=key, plan=schedule, pre=pre)
                batches[job['id']] = entry
                changed = [d for c in job['changes'] for d in c.get('depends', [])]
                entry['invalidated'] = self._invalidate(
                    list(self.state['artifacts']) if schedule['uncertain'] or any(
                        not c.get('depends') or c.get('global') or c.get('ripple')
                        for c in job['changes']) else changed)
                save(self.path, self.state)
                guard()
                start = time.monotonic()
                if tracking:
                    probe = isolation['probe']
                    if isinstance(probe, ShotProbe):
                        hits, renders = probe.hits, probe.renders
                    decision = adaptive_isolation(guard=guard, **isolation)
                    entry['tracking'] = dict(selected=decision['selected'],
                                             flags=decision['window']['first'])
                    if isinstance(probe, ShotProbe):
                        entry['tracking']['diagnostics'] = dict(
                            hits=probe.hits-hits, renders=probe.renders-renders)
                apply(changes)
                guard()
                if self.audit:
                    self.audit()
                    guard()
                entry.update(post=snapshot(), phase='checking', edit_s=time.monotonic()-start)
                save(self.path, self.state)
            start = time.monotonic()
            proofs = []
            for part in schedule.get('passes', [schedule]):
                guard()
                frames = part['span'][1]-part['span'][0]
                memory_watchdog.check()
                report = verify(part)
                guard()
                if (snapshot() != entry['post'] or signature(identity, files) != key
                        or report['frames'] != frames):
                    raise RuntimeError('Stale inputs or incomplete check')
                proofs.append(report)
            proof = (proofs[0] if len(proofs) == 1 else
                     dict(frames=sum(x['frames'] for x in proofs), passes=proofs))
            entry.update(phase='verified', proof=proof, check_s=time.monotonic()-start)
            save(self.path, self.state)
            return entry


def dashboard(directory):
    path = Path(directory)/'adaptive.json'
    if not path.exists():
        return dict(verified=0, batches={}, analysis_hits=0, analysis_misses=0, retained=[])
    state = json.loads(path.read_text())
    batches = state['batches']
    return dict(verified=sum(b['phase']=='verified' for b in batches.values()),
                analysis_hits=state['hits'], analysis_misses=state['misses'],
                retained=list(state['artifacts']), batches={
                    k:{field:v[field] for field in ('phase','plan','edit_s','check_s',
                       'tracking','invalidated','proof') if field in v} for k,v in batches.items()})


@memory_watchdog.monitored
def render_range(project, output, schedule, origin, total, guard, timeout=300):
    """Render a single new movie on the authorized copy. Caller holds live access."""
    output = Path(output).resolve()
    a,b = schedule['span']
    guard()
    if schedule['mode'] == 'delivery' and [a,b] != [0,total]:
        raise ValueError('Delivery must cover the whole timeline')
    if (output.exists() or output.suffix != '.mov' or not 0 <= a < b <= total
            or project.GetCurrentRenderMode() != 1 or project.IsRenderingInProgress()
            or project.GetCurrentRenderFormatAndCodec()['format'] != 'mov'):
        raise ValueError('Need an idle single-clip MOV preset and unused output')
    w,h = schedule['size']
    settings = dict(SelectAllFrames=(a,b)==(0,total), TargetDir=str(output.parent),
                    CustomName=output.stem, ExportVideo=True, ExportAudio=True,
                    FormatWidth=w, FormatHeight=h)
    if not settings['SelectAllFrames']:
        settings.update(MarkIn=origin+a, MarkOut=origin+b-1)
    if not project.SetRenderSettings(settings):
        raise RuntimeError('Rejected preview settings')
    guard()
    memory_watchdog.check()
    require_clean(project.GetCurrentTimeline())
    job = project.AddRenderJob()
    guard()
    if not job or not project.StartRendering(job):
        raise RuntimeError('Check render queue before retry')
    start = time.monotonic()
    # Poll short jobs promptly without running the live claim and timeline
    # checks at the same high rate. Always guard again before reading results.
    interval = .05 if b-a <= 120 else .2
    checkpoint = start
    while project.IsRenderingInProgress():
        time.sleep(interval)
        now = time.monotonic()
        if now-checkpoint >= .2:
            guard()
            checkpoint = now
        if now-start > timeout:
            raise TimeoutError('Inspect active job before retry')
    guard()
    if project.GetRenderJobStatus(job)['JobStatus'] != 'Complete' or not output.is_file():
        raise RuntimeError('Unverified render')
    return output


def native_check(project, timeline_id, output, schedule, evidence, guard):
    """Render and check an approved stereo conform. Keep diagnostics separate."""
    from fractions import Fraction
    from resolve_iteration import inspect_output

    guard()
    timeline = project.GetCurrentTimeline()
    if timeline.GetUniqueId() != timeline_id:
        raise RuntimeError('Working timeline changed')
    if evidence.get('tracked') and not evidence.get('manifest'):
        raise ValueError('Missing tracking sidecar')
    if not Path(evidence['master']).is_file() or evidence.get('picture_only'):
        raise ValueError('Supply an aligned picture and stereo reference')
    origin = timeline.GetStartFrame()
    total = timeline.GetEndFrame()-origin
    if schedule['mode'] == 'delivery' and schedule['span'] != [0,total]:
        raise ValueError('Delivery must cover the whole timeline')
    fps = Fraction(str(timeline.GetSetting('timelineFrameRate')))
    movie = render_range(project, output, schedule, origin, total, guard)
    spec = dict(evidence, mode=schedule['mode'])
    proof = inspect_output(movie, spec, fps, total, tuple(schedule['span']),
                           tuple(schedule['size']), schedule['workers'] > 1)
    guard()
    return proof


class ShotProbe:
    """One live operator, one shot and immutable scoring rules per instance.

    revision() must include native version, solve generation and all live inputs.
    Never retain the instance across handoff, manual edits or final delivery.
    """
    def __init__(self, *, start, count, size, fps, clean, regions, revision,
                 render, guard, dependencies=(), clean_start=0, fraction=.002):
        from copy import deepcopy
        if (any(type(v) is not int or v < 0 for v in (start, count, clean_start))
                or count < 3 or not regions or 'temporal' in regions):
            raise ValueError("Invalid diagnostic shot")
        self.schedule = dict(mode='review', span=[start, start+count], size=list(size))
        self.count, self.fps, self.clean_start = count, fps, clean_start
        self.clean, self.files = clean, [clean, *dependencies]
        self.regions, self.fraction = deepcopy(regions), fraction
        self.revision, self.render, self.guard = revision, render, guard
        self.hits = self.renders = 0
        self._reports = {}

    def _key(self):
        self.guard()
        state = self.revision()
        if not state:
            raise ValueError("Missing live solve revision")
        return signature(state, self.files)

    def __call__(self):
        from copy import deepcopy
        from tracking_qc import diagnostic_frames, isolation_stream
        key = self._key()
        if key in self._reports:
            self.hits += 1
            return deepcopy(self._reports[key])
        memory_watchdog.check()
        path = self.render(deepcopy(self.schedule))
        self.renders += 1
        frames = diagnostic_frames(self.clean, path, self.count, self.fps,
                                   clean_start=self.clean_start, size=self.schedule['size'])
        report = isolation_stream(frames, self.regions, count=self.count,
                                  fraction=self.fraction,
                                  parallel=workers(os.cpu_count() or 1, memory_gib(), False) > 1)
        if self._key() != key:
            raise RuntimeError("Diagnostic inputs changed during verification")
        self._reports[key] = deepcopy(report)
        return report
