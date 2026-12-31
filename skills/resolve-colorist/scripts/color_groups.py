"""Profile groups and render-derived lighting suggestions. Group indices start at zero."""
import argparse
import json
from statistics import median


def group_plan(routes):
    groups = {}
    levels = {'sony-slog3-cine': 2, 'nano-dlog-m': 1, 'iphone-sdr': 1}
    for i, route in enumerate(routes):
        key = route['profile']
        if key not in levels or route['range'] != levels[key]:
            raise ValueError('Unverified profile or range')
        groups.setdefault(key, []).append(i)
    if not groups:
        raise ValueError('Empty timeline')
    return groups


def affected(old, new):
    """Invalidate both former and current members, including membership changes."""
    dirty = set()
    if old.get('items') != new.get('items'):
        return sorted({i for s in (old, new) for ids in s['groups'].values() for i in ids})
    for key in old['groups'].keys() | new['groups'].keys():
        if any(old[k].get(key) != new[k].get(key) for k in ('groups','pre','post')) or (
                old['timeline'] != new['timeline']):
            for state in (old, new):
                dirty.update(state['groups'].get(key, []))
    return sorted(dirty)


def scenes(shots):
    """Suggest contiguous lighting runs. An explicit scene label overrides inference."""
    runs = []
    labeled = {}
    previous = None
    for shot in shots:
        mid = shot['after']['mid']
        rgb = [median(v) for v in zip(*(x['after'] for x in shot['parade']))]
        cast = rgb[0]-rgb[2]
        label = shot.get('scene')
        if label:
            if label not in labeled:
                labeled[label] = []
                runs.append(labeled[label])
            labeled[label].append(shot)
            previous = None
            continue
        if not previous or abs(mid-previous[0]) > .16 or abs(cast-previous[1]) > .09:
            runs.append([])
        runs[-1].append(shot)
        previous = mid,cast,label
    result = []
    for run in runs:
        center = median(s['after']['mid'] for s in run)

        def risk(s):
            if not s.get('tonal',{}).get('anchor_eligible', True):
                return float('inf')
            a = s['after']
            face = [v['after']['luma'] for v in s['skin']]
            if any(v['after'].get('angle', 0) is None for v in s['skin']):
                return float('inf')
            return (4*(a['clipped']+a['black']) + abs(a['mid']-center)
                    + (max(face)-min(face) if face else .25))
        best = min(run, key=risk)
        anchor = best['id'] if risk(best) < float('inf') else None
        result.append(dict(members=[s['id'] for s in run], anchor=anchor,
                           light='low' if center < .28 else 'bright' if center > .58 else 'mid',
                           scene=run[0].get('scene')))
    return result


def changed_pixels(before, after, counts):
    """Compare RGB48 renders, including controls invisible in Resolve graph metadata."""
    import numpy as np
    pairs = zip(before, after, strict=True)
    dirty = []
    for i, count in enumerate(counts):
        if type(count) != int or count <= 0:
            raise ValueError('Invalid frame count')
        changed = False
        for _ in range(count):
            pair = next(pairs, None)
            if pair is None or pair[0].shape != pair[1].shape:
                raise ValueError('Missing or mismatched proof')
            changed |= not np.array_equal(*pair)
        if changed:
            dirty.append(i)
    if next(pairs, None) is not None:
        raise ValueError('Extra frames')
    return dirty


def render_changes(base, grade, marks):
    import av
    def frames(c):
        for f in c.decode(video=0):
            yield f.to_ndarray(format='rgb48le')
    with av.open(base) as a, av.open(grade) as b:
        if a.streams.video[0].average_rate != b.streams.video[0].average_rate:
            raise ValueError('Mismatched frame rate')
        return changed_pixels(frames(a),frames(b),[s['frames'] for s in marks])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first', type=argparse.FileType())
    parser.add_argument('second', nargs='?', type=argparse.FileType())
    parser.add_argument('--renders', nargs=2, metavar=('BASE','GRADE'))
    args = parser.parse_args()
    first = json.load(args.first)
    if args.renders:
        result = render_changes(*args.renders, first)
    elif args.second:
        result = affected(first, json.load(args.second))
    else:
        result = scenes(first['shots'])
    print(json.dumps(result, indent=2))
