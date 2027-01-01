"""Verify visible composites against independent, output-resolution annotations."""
import hashlib
import json
from pathlib import Path

import av
import numpy as np

from av_critic import check_time


def _visible(source, rendered):
    if source.shape != rendered.shape or source.ndim != 3 or source.shape[2] != 3:
        raise ValueError("Align clean and rendered RGB frames")
    return np.max(np.abs(rendered.astype(np.int16) - source), axis=2) > 48


def mask_errors(source, rendered, labels, previous=None):
    """255 = protected subject, 0 = exposed insert, 128 = unscored."""
    visible = _visible(source, rendered)
    if labels.shape != visible.shape or not np.isin(labels, [0, 128, 255]).all():
        raise ValueError("Invalid matte labels")
    fg, bg = labels == 255, labels == 0
    if min(fg.sum(), bg.sum()) < 16:
        raise ValueError("Insufficient occlusion samples")
    if previous is not None:
        old, seen = previous
        changed = (old != labels) & (old != 128) & (labels != 128)
        if changed.sum() >= 16 and (visible != seen)[changed].mean() < .25:
            raise ValueError("Possibly frozen matte")
    wrong = (fg & visible) | (bg & ~visible)
    edge = np.zeros_like(fg)
    # Compare both sides even when uncertain antialiased pixels were excluded.
    for axis in (0, 1):
        a, b, band = (np.swapaxes(m, 0, axis) for m in (fg, bg, edge))
        for step in range(1, 5):
            crossing = (a[step:] & b[:-step]) | (b[step:] & a[:-step])
            band[step:] |= crossing
            band[:-step] |= crossing
    if edge.any() and wrong[edge].mean() > .15:
        raise ValueError("Foreground edge leakage")
    if max(wrong[fg].mean(), wrong[bg].mean()) > .03:
        raise ValueError("Foreground occlusion or background spill")
    return labels, visible


def placement(source, rendered, expected, kind):
    """Compare the insert footprint with an independently projected bounding box."""
    if kind not in ('camera', 'surface') or len(expected) != 4 or not np.isfinite(expected).all():
        raise ValueError("Invalid tracking reference")
    x, y, w, h = expected
    if min(w, h) <= 0:
        raise ValueError("Invalid reference size")
    yy, xx = np.nonzero(_visible(source, rendered))
    if len(xx) < 12:
        raise ValueError("Insufficient insert contrast")
    # Suppress isolated codec noise around a high-contrast insert.
    left, right = np.percentile(xx, [.5, 99.5])
    top, bottom = np.percentile(yy, [.5, 99.5])
    drift = float(np.hypot((left+right+1)/2-x, (top+bottom+1)/2-y))
    sx, sy = (right-left+1)/w, (bottom-top+1)/h
    if drift > (3 if kind == 'camera' else max(3, .16*w)):
        raise ValueError(f"{kind} drift {drift:.2f}px")
    if max(abs(sx-1), abs(sy-1)) > .20:
        raise ValueError(f"{kind} scale {sx:.2f} x {sy:.2f}")
    if abs(sx/sy-1) > .24:
        raise ValueError(f"{kind} deformation")
    return dict(drift=drift, width_ratio=float(sx), height_ratio=float(sy))


def verify_tracking(path, fps, frames, manifest, *, interval=None):
    """Stream every declared frame. Never count solver metadata as visual evidence."""
    root = Path(manifest).parent
    spec = json.loads(Path(manifest).read_text())
    clean = root / spec['clean']
    if clean.samefile(path) or not spec['shots']:
        raise ValueError("Independent clean plate and tracking shots required")
    checks = {}
    for shot in spec['shots']:
        start, end = shot['start'], shot['end']
        if not 0 <= start < end <= frames or len(shot['samples']) != end-start:
            raise ValueError("Incomplete tracking coverage")
        for i, sample in enumerate(shot['samples'], start):
            if i in checks:
                raise ValueError("Overlapping shots require isolated passes")
            checks[i] = shot['kind'], sample, i == start
    first_frame, stop = (0, frames) if interval is None else interval
    if not 0 <= first_frame < stop <= frames:
        raise ValueError("Invalid tracking excerpt")
    checks = {i: row for i, row in checks.items() if first_frame <= i < stop}
    if not checks:
        raise ValueError("Missing tracking coverage in excerpt")
    scores = []
    previous = None
    with av.open(str(clean)) as a, av.open(str(path)) as b:
        count = 0
        source_frames = a.decode(video=0)
        if interval is not None:
            from itertools import islice
            from playback import reference_frames
            source_frames = islice(reference_frames(a, fps, first_frame), stop-first_frame)
        for i, (raw, final) in enumerate(zip(source_frames, b.decode(video=0), strict=True), first_frame):
            count += 1
            check_time(raw.time, i, fps)
            check_time(final.time, i-first_frame, fps)
            if i not in checks:
                continue
            kind, sample, first = checks[i]
            source, rendered = (f.to_ndarray(format='rgb24') for f in (raw, final))
            try:
                if kind == 'mask':
                    labels = np.load(root / sample, allow_pickle=False)
                    previous = mask_errors(source, rendered, labels, None if first else previous)
                    metrics = {}
                else:
                    metrics = placement(source, rendered, sample, kind)
            except ValueError as error:
                raise ValueError(f"{kind} frame {i}: {error}") from error
            scores.append(dict(frame=i, kind=kind, **metrics))
    if count != stop-first_frame or len(scores) != len(checks):
        raise ValueError("Missing tracking frames")
    return scores


def _chroma(rgb):
    # Explicit channel operations avoid a reduction over millions of tiny rows.
    r, g, b = rgb.transpose(2, 0, 1)
    return np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)


def _lost_chroma(chroma, probe):
    # Compare against ceil(chroma / 2) to keep strict half loss exact in uint8.
    return _chroma(probe) < ((chroma >> 1) + (chroma & 1))


def isolation_report(frames, *, count, tolerance_px, spill_limit=.05, miss_limit=.15, run=3, flash_limit=.25):
    """Score aligned RGB8 full-desaturation probes against independent ROI labels.

    Each triple is (clean, probe, labels). Label target cores 255, protected
    background 0 and unscored pixels 128. Crop around a single moving target.
    """
    add, finish = _region(count=count, tolerance_px=tolerance_px, spill_limit=spill_limit,
                          miss_limit=miss_limit, run=run, flash_limit=flash_limit)
    for triple in frames:
        add(*triple)
    return finish()


def _region(*, count, tolerance_px, spill_limit=.05, miss_limit=.15, run=3, flash_limit=.25):
    if not (type(run) is int and 1 <= run <= count and np.isfinite(tolerance_px)
            and tolerance_px > 0 and 0 <= spill_limit < 1 and 0 <= miss_limit < 1
            and spill_limit <= flash_limit <= 1):
        raise ValueError("Invalid isolation limits")
    limits = dict(drift=tolerance_px, spill=spill_limit, miss=miss_limit)
    streak = dict.fromkeys(limits, 0)
    failures = {}
    dropouts = []
    reference = hashlib.sha256()
    scores = []
    origin = None

    def add(clean, probe, labels):
        nonlocal origin
        i = len(scores)
        if (clean.shape != probe.shape or clean.ndim != 3 or clean.shape[2] != 3
                or clean.dtype != np.uint8 or probe.dtype != np.uint8
                or labels.shape != clean.shape[:2] or not np.isin(labels, [0, 128, 255]).all()):
            raise ValueError("Invalid isolation evidence")
        reference.update(str(clean.shape).encode())
        reference.update(clean if clean.flags.c_contiguous else clean.tobytes())
        reference.update(labels.astype(np.uint8, copy=False).tobytes())
        chroma = _chroma(clean)
        valid = chroma > 24
        target = valid & (labels == 255)
        protected = valid & (labels == 0)
        if min(target.sum(), protected.sum()) < 16:
            raise ValueError(f"Insufficient color evidence at frame {i}")
        changed = valid & _lost_chroma(chroma, probe)
        # Measure changes in relative position, allowing a fixed feather offset.
        delta = None
        if changed.sum() >= 16:
            delta = np.mean(np.nonzero(changed), axis=1) - np.mean(np.nonzero(target), axis=1)
        if i == 0:
            origin = delta
        drift = None if delta is None or origin is None else float(np.linalg.norm(delta-origin))
        row = dict(frame=i, drift=drift, spill=float(changed[protected].mean()),
                   miss=float((~changed[target]).mean()))
        scores.append(row)
        if row['spill'] >= flash_limit:
            failures.setdefault('flash', i)
        if row['miss'] >= .25:
            dropouts.append(i)
            failures.setdefault('dropout', i)
        for key, limit in limits.items():
            streak[key] = streak[key]+1 if row[key] is not None and row[key] > limit else 0
            if streak[key] >= run:
                failures.setdefault(key, i-run+1)

    def finish():
        if len(scores) != count:
            raise ValueError("Incomplete isolation probe")
        return dict(limits=dict(limits, flash=flash_limit), run=run, reasons=list(failures), first=failures,
                    dropouts=dropouts, frames=scores, reference=reference.hexdigest())

    return add, finish


def isolation_regions(**regions):
    """Combine independent probes without averaging away a local failure."""
    if not regions or len({len(r['frames']) for r in regions.values()}) != 1:
        raise ValueError("Regions must cover the same shot")
    first = {f"{name}.{key}": frame for name, r in regions.items()
             for key, frame in r['first'].items()}
    return dict(reasons=list(first), first=first, regions=regions,
                limits={k: v['limits'] for k, v in regions.items()},
                run={k: v['run'] for k, v in regions.items()},
                reference={k: v['reference'] for k, v in regions.items()},
                frames=[dict(zip(regions, row)) for row in
                        zip(*(r['frames'] for r in regions.values()), strict=True)])


def isolation_flicker(frames, *, count, fraction=.002):
    """Check for brief gains and losses between agreeing neighboring probes."""
    add, finish = _temporal(count, fraction)
    for pair in frames:
        add(*pair)
    return finish()


def _temporal(count, fraction):
    if not 0 < fraction < 1 or count < 3:
        raise ValueError("Invalid temporal isolation limits")
    reference = hashlib.sha256()
    rows, loss, gain = [], [], []
    older = previous = None

    def add(clean, probe):
        nonlocal older, previous
        i = len(rows)
        if (clean.shape != probe.shape or clean.ndim != 3 or clean.shape[2] != 3
                or clean.dtype != np.uint8 or probe.dtype != np.uint8):
            raise ValueError("Invalid RGB8 probe")
        reference.update(clean if clean.flags.c_contiguous else clean.tobytes())
        chroma = _chroma(clean)
        active = (chroma > 17) & _lost_chroma(chroma, probe)
        if previous is not None and previous.shape != active.shape:
            raise ValueError("Changed probe dimensions")
        if older is not None:
            mid = rows[-1]
            mid['loss'] = float((older & ~previous & active).mean())
            mid['gain'] = float((~older & previous & ~active).mean())
            if mid['loss'] > fraction:
                loss.append(i-1)
            if mid['gain'] > fraction:
                gain.append(i-1)
        rows.append(dict(frame=i))
        older, previous = previous, active

    def finish():
        if len(rows) != count:
            raise ValueError("Incomplete temporal probe")
        first = {key: hits[0] for key, hits in [('loss', loss), ('gain', gain)] if hits}
        return dict(reasons=list(first), first=first, frames=rows, loss=loss, gain=gain,
                    reference=reference.hexdigest(), run=1, limits=dict(fraction=fraction))

    return add, finish


def diagnostic_frames(clean, probe, count, fps, *, clean_start=0, size=None):
    """Decode each movie once. The probe must contain exactly the shot."""
    from itertools import islice
    from fractions import Fraction

    fps = Fraction(str(fps))
    if count < 1 or clean_start < 0 or fps <= 0:
        raise ValueError("Invalid diagnostic range")
    with av.open(str(clean)) as a, av.open(str(probe)) as b:
        for movie in (a, b):
            if len(movie.streams.video) != 1 or movie.streams.video[0].average_rate != fps:
                raise ValueError("Diagnostic video rate or count changed")
        raw = islice(a.decode(video=0), clean_start, clean_start + count)
        seen = 0
        for i, (x, y) in enumerate(zip(raw, b.decode(video=0), strict=True)):
            if size is not None and (x.width, x.height) != tuple(size):
                raise ValueError("Unexpected diagnostic dimensions")
            check_time(x.time, clean_start + i, fps)
            check_time(y.time, i, fps)
            seen += 1
            yield x.to_ndarray(format='rgb24'), y.to_ndarray(format='rgb24')
        if seen != count:
            raise ValueError("Incomplete diagnostic range")


def isolation_stream(frames, regions, *, count, fraction=.002, parallel=False):
    """Each region supplies a slice, independent labels(index, crop) and limits."""
    if not regions or 'temporal' in regions:
        raise ValueError("Supply named regions distinct from temporal")
    temporal, finish = _temporal(count, fraction)
    checks = {name: (crop, labels, *_region(count=count, **options))
              for name, (crop, labels, options) in regions.items()}
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import nullcontext

    # Only one temporal update may be outstanding. Regional callbacks stay
    # on the caller thread and must treat the shared RGB arrays as read-only.
    pending = None
    with (ThreadPoolExecutor(1) if parallel else nullcontext()) as pool:
        for i, (clean, probe) in enumerate(frames):
            if pool:
                if pending is not None:
                    pending.result()
                pending = pool.submit(temporal, clean, probe)
            else:
                temporal(clean, probe)
            for crop, labels, add, _ in checks.values():
                roi = clean[crop]
                add(roi, probe[crop], labels(i, roi))
        if pending is not None:
            pending.result()
    return isolation_regions(temporal=finish(), **{
        name: done() for name, (_, _, _, done) in checks.items()})
