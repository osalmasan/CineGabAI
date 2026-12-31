"""Compare aligned SDR cuts, preserving the first shot as a pixel control."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
import sys
from pathlib import Path

import av
import numpy as np

import tonal
from exposure_match import sample_plan, read_patches, check_matches
from window_check import decode, distance, vector


def scopes(frame):
    rgb = frame.astype(np.float32) / 255
    y = rgb @ np.array([.2126, .7152, .0722], dtype=np.float32)
    radius = np.hypot((rgb[:,:,2]-y)/1.8556, (rgb[:,:,0]-y)/1.5748)
    low, mid, high = np.percentile(y, [1, 50, 99], overwrite_input=True)
    peak = np.maximum(np.maximum(frame[:,:,0], frame[:,:,1]), frame[:,:,2])
    return dict(low=float(low), mid=float(mid), high=float(high),
                chroma90=float(np.percentile(radius, 90, overwrite_input=True)),
                clipped=float((peak == 255).mean()),
                black=float((peak == 0).mean()))


def read_cube(path):
    """Read a red-fastest 3D cube with unit input and output domains."""
    lines = [line.split('#')[0].strip() for line in Path(path).read_text().splitlines()]
    rows = [line for line in lines if line and not line.startswith("TITLE ")]
    key, count = rows[0].split()
    n = int(count)
    if key != "LUT_3D_SIZE" or not 2 <= n <= 129:
        raise ValueError("Expected a simple 3D cube")
    table = np.loadtxt(rows[1:])
    if table.shape != (n**3, 3) or not np.all((table >= 0) & (table <= 1)):
        raise ValueError("Expected bounded RGB triples")
    return table.reshape(n, n, n, 3)


def apply_cube(rgb, cube):
    coords = rgb[:, ::-1] * (len(cube)-1)
    lower = coords.astype(int).clip(0, len(cube)-2)
    frac = coords - lower
    out = np.zeros_like(coords, dtype=float)
    for corner in product([0, 1], repeat=3):
        weights = np.prod(np.where(corner, frac, 1-frac), axis=1)
        out += cube[tuple((lower+corner).T)] * weights[:, None]
    return out


def look_errors(before, after, cube):
    stride = max(1, min(before.shape[:2]) // 34)
    a, b = [f[stride//2::stride, stride//2::stride].reshape(-1, 3)/255
            for f in (before, after)]
    once = apply_cube(a, cube)
    return [float(np.abs(b-v).mean()*255) for v in (a, once, apply_cube(once, cube))]


def measure(frames, crop):
    if any(f.shape != frames[0].shape for f in frames[1:]):
        raise ValueError("Mismatched frames")
    h, w = frames[0].shape[:2]
    left, top, right, bottom = crop
    l, t, r, b = round(left*w), round(top*h), round(right*w), round(bottom*h)
    if l >= r or t >= b:
        raise ValueError("Empty picture")
    readings, tones = [], []
    previous = None
    for frame in frames:
        active = frame[t:b,l:r]
        if previous is not None and np.array_equal(previous, active):
            readings.append(readings[-1])
            tones.append(tones[-1])
        else:
            readings.append(scopes(active))
            stride = 4 if min(active.shape[:2]) >= 360 else 1
            sample = active[::stride,::stride].astype(np.float32)
            tones.append(tonal.measure_luma(sample @ np.array([.2126,.7152,.0722],np.float32) / 2.55))
        previous = active
    return frames, readings, (l,t,r,b), tones


def measured_frames(sources, plan):
    """Decode each source in order. Bound queued frame sets even for UHD sources."""
    stream = zip(*sources, strict=True)
    pending = deque()
    with ThreadPoolExecutor(max_workers=6) as pool:
        for shot in plan:
            for _ in range(shot['frames']):
                frames = next(stream, None)
                if frames is None:
                    raise ValueError('Missing or mismatched frames')
                budget = max(1, min(6, (128 << 20) // max(1, sum(f.nbytes for f in frames))))
                pending.append(pool.submit(measure, frames, shot['crop']))
                if len(pending) >= budget:
                    yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()
        if next(stream, None) is not None:
            raise ValueError("Unexpected trailing footage")


def compare(before, after, plan, cube=None, *, stage=None, batch=False):
    return compare_chain([before,after], plan, [stage], cube, batch=batch)[0]


def check_patches(pair, i, bounds, shot, report, samples, parade, batch):
    l, t, r, b = bounds
    stage, issues = report["stage"], report["issues"]
    skin, marks = shot.get("skin", []), shot["check"]
    for frame, x, y, size in skin:
        if frame != i:
            continue
        if not 0 < size <= min(x-l, r-x, y-t, b-y):
            raise ValueError("Skin patch outside active picture")
        patches = [a[y-size:y+size, x-size:x+size] for a in pair]
        try:
            first, last = map(vector, patches)
        except ValueError:
            if not batch:
                raise
            issues.append([i, "unreliable skin"])
            first, last = [dict(luma=float(p.mean((0,1)) @ [.2126,.7152,.0722]/255),
                                angle=None, chroma=None) for p in patches]
        samples.append(dict(frame=i, before=first, after=last))
        if first["angle"] is None or stage in ("cst", "balance", "skin"):
            continue
        if distance(first["angle"], last["angle"]) > 2:
            issues.append([i, "skin hue"])
        if stage in ("exposure", "window", "match"):
            continue
        if abs(first["luma"] - last["luma"]) > .01:
            issues.append([i, "skin luma"])
        if abs(last["chroma"]/first["chroma"] - 1) > .05:
            issues.append([i, "skin chroma"])
    for frame, x, y, size in marks:
        if frame != i:
            continue
        if not 0 < size <= min(x-l, r-x, y-t, b-y):
            raise ValueError("Check patch outside active picture")
        rgb = [a[y-size:y+size, x-size:x+size].mean((0,1))/255 for a in pair]
        if any(v.min() < .06 or v.max() > .94 or np.ptp(v) > .12 for v in rgb):
            issues.append([i, "unreliable neutral"])
        if np.ptp(rgb[1]) > np.ptp(rgb[0]) + .01:
            issues.append([i, "neutral drift"])
        parade.append(dict(frame=i, before=rgb[0].tolist(), after=rgb[1].tolist()))


def check_look_frame(pair, bounds, row, issues, frame):
    """Measure corresponding shadow pixels in matched and styled display proofs."""
    for metric, limit, label in [('low', .03, 'shadow level'), ('mid', .05, 'look exposure'),
                                 ('high', .05, 'highlight level')]:
        if abs(row['after'][metric]-row['before'][metric]) > limit:
            issues.append([frame, label])
    l,t,r,b = bounds
    # Sample the matched image's darkest decile. Keep clipping checks full resolution.
    samples = [a[t:b:4,l:r:4].astype(np.float32)/255 for a in pair]
    y = samples[0] @ np.array([.2126,.7152,.0722], dtype=np.float32)
    mask = y <= np.percentile(y,10)
    rgb = [v[mask].mean(axis=0, dtype=float) for v in samples]
    row['shadow_rgb'] = dict(before=rgb[0].tolist(), after=rgb[1].tolist())
    if np.ptp(rgb[1]-rgb[0]) > .025:
        issues.append([frame, 'shadow cast shift'])


def check_look_matches(report, plan):
    """Compare look response within lighting groups, even across intervening scenes."""
    issues = report['issues']
    limits = dict(low=.03, mid=.03, high=.05, chroma90=.025)
    anchors = {}
    for shot, mark in zip(report['shots'], plan, strict=True):
        shot['balance_shift'] = np.median(
            [np.subtract(p['after'],p['before']) for p in shot['parade']], axis=0).tolist()
        if mark.get('look_anchor') is True:
            if not mark.get('scene') or mark['scene'] in anchors:
                raise ValueError('Select one look anchor per lighting group')
            anchors[mark['scene']] = shot
    start = 0
    for index, (shot, mark) in enumerate(zip(report['shots'], plan, strict=True)):
        scene = mark.get('scene')
        for patch in shot['parade']:
            if np.ptp(np.subtract(patch['after'],patch['before'])) > .01:
                issues.append([patch['frame'], 'neutral cast shift'])
        if mark.get('skin_hold'):
            issues.append([start, 'unverified skin reference'])
        if not scene and len(plan) > 1:
            issues.append([start, 'unverified lighting group'])
        if scene:
            anchor = anchors.setdefault(scene, shot)
            shot['anchor'] = anchor['id']
            shot['scene'] = scene
            if np.ptp(np.subtract(shot['balance_shift'],anchor['balance_shift'])) > .01:
                issues.append([start, 'scene match balance'])
            shot['anchor_delta'] = {
                side: {key: shot[side][key]-anchor[side][key] for key in limits}
                for side in ('before','after')}
            for key, limit in limits.items():
                delta = shot['anchor_delta']
                if abs(delta['after'][key]-delta['before'][key]) > limit:
                    issues.append([start, 'scene match '+key])
        if index:
            cut = report['cuts'][index-1]
            cut['same_scene'] = bool(scene and scene == plan[index-1].get('scene'))
            previous = report['shots'][index-1]
            cut['balance_difference'] = float(np.ptp(np.subtract(
                shot['balance_shift'], previous['balance_shift'])))
            if cut['same_scene']:
                if cut['balance_difference'] > .01:
                    issues.append([start, 'cut match balance'])
                for key, limit in limits.items():
                    if cut['after'][key] > cut['before'][key]+limit:
                        issues.append([start, 'cut match '+key])
        start += mark['frames']
    issues.sort(key=lambda issue: issue[0])


def compare_chain(sources, plan, stages, cube=None, *, batch=False):
    """Run adjacent comparisons together, preserving the per-stage checks and order."""
    if not stages or len(sources) != len(stages)+1:
        raise ValueError("Provide one source and one render per stage")
    if len(plan) < (1 if all(stages) else 2) or len({s["id"] for s in plan}) != len(plan):
        raise ValueError("Require a distinct reference and comparison shots")
    reports = [dict(shots=[], cuts=[], issues=[], stage=stage,
                    evidence='Rec.709 render measurements') for stage in stages]
    subject_stages = {'exposure','match','look'}
    marked = any('exposure_ref' in s or 'protect' in s for s in plan)
    stream = measured_frames(sources, plan)
    measurements = [[] for _ in stages]
    start = 0
    for shot in plan:
        end = start + shot["frames"]
        marks = shot["check"]
        skin = shot.get("skin", [])
        if any(stages) and (not skin and shot.get("faces") != "none"):
            raise ValueError("Mark visible skin or explicitly record no faces")
        if any(stages) and (end <= start or len({row[0] for row in marks}) < 2):
            raise ValueError("Need reference checks on multiple frames")
        if skin and len({row[0] for row in skin}) < 2:
            raise ValueError("Check skin across multiple frames")
        if not marks or any(not start <= row[0] < end for row in marks + skin):
            raise ValueError("Supply check patches within each shot")
        left, top, right, bottom = shot["crop"]
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Invalid active picture")
        regions = sample_plan(shot,start,end) if marked else {}
        accumulators = [([],[],[]) for _ in stages]
        for items in measurements:
            items.append(([],[]))
        for i in range(start, end):
            frames, readings, (l,t,r,b), tones = next(stream)
            for index, report in enumerate(reports):
                stage = report["stage"]
                shots, issues, cuts = report["shots"], report["issues"], report["cuts"]
                rows, parade, samples = accumulators[index]
                pair = frames[index:index+2]
                old, new = readings[index:index+2]
                for side in (0,1):
                    measurements[index][-1][side].append(tones[index+side])
                if not stage and not start and not np.array_equal(*pair):
                    issues.append([i, "anchor changed"])
                if stage == "reload" and not np.array_equal(*pair):
                    issues.append([i, "reload changed"])
                check_patches(pair, i, (l,t,r,b), shot, report, samples, parade, batch)
                if batch and stage == "cst" and np.array_equal(*pair):
                    issues.append([i, "unchanged input"])
                for metric, label in (("clipped", "clipping"), ("black", "crush")):
                    if new[metric] > old[metric] + .0001:
                        issues.append([i, label])
                row = dict(before=old, after=new)
                if i in regions and (stage in subject_stages or cube is not None):
                    read_patches(pair,(l,t,r,b),i,regions[i],report,row)
                if stage == 'look' or cube is not None:
                    check_look_frame(pair, (l,t,r,b), row, issues, i)
                if start and cube is not None:
                    errors = look_errors(pair[0][t:b,l:r], pair[1][t:b,l:r], cube)
                    row["look_errors"] = errors
                    if errors[1] >= min(errors[0], errors[2]) or errors[1] > 2:
                        issues.append([i, "look response"])
                if i == start and shots:
                    previous = shots[-1]["frames"][-1]
                    cut = dict(frame=i)
                    for side in ("before", "after"):
                        cut[side] = {k: abs(row[side][k]-previous[side][k])
                                     for k in ("mid", "chroma90", "low", "high")}
                    cuts.append(cut)
                rows.append(row)
        for report, (rows, parade, samples) in zip(reports, accumulators):
            summary = dict(id=shot["id"], parade=parade, skin=samples, frames=rows)
            for side in ("before", "after"):
                summary[side] = {k: float(np.median([v[side][k] for v in rows])) for k in rows[0][side]}
            report["shots"].append(summary)
        start = end
    next(stream, None)  # Enforce equal lengths and reject extra footage.
    for report, measured in zip(reports,measurements,strict=True):
        if report['stage'] == 'look' or cube is not None:
            check_look_matches(report, plan)
        if report['stage'] == 'match' or (marked and (
                report['stage'] in subject_stages or cube is not None)):
            check_matches(report, plan)
        if report['stage'] != 'cst':
            tonal.review(report,plan,measured)
    return reports


if __name__ == "__main__":
    base, grade, marks, *paths = sys.argv[1:]
    cube = read_cube(*paths) if paths else None
    with av.open(base) as a, av.open(grade) as b:
        streams = [c.streams.video[0] for c in (a,b)]
        if streams[0].average_rate != streams[1].average_rate or any(
                s.codec_context.colorspace != 1 or s.codec_context.color_range != 1
                for s in streams):
            raise ValueError("Require matched video-range Rec.709 renders")
        report = compare(decode(a), decode(b), json.loads(Path(marks).read_text()), cube)
    report["issues"].extend(report.get("tonal_holds",[]))
    print(json.dumps(report))
    sys.exit(int(bool(report["issues"])))
