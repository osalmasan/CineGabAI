"""Compare matched SDR proof renders against manually marked portrait regions."""
import json
import math
import sys
from pathlib import Path

import av
import numpy as np


def vector(patch):
    """Rec.709 chroma plane, angle counterclockwise from positive Cb."""
    r, g, b = patch.mean(axis=(0, 1)) / 255
    y = .2126*r + .7152*g + .0722*b
    cb, cr = (b-y)/1.8556, (r-y)/1.5748
    radius = math.hypot(cb, cr)
    if radius < .02 or y < .08 or y > .92 or np.any((patch == 0) | (patch == 255)):
        raise ValueError("Unreliable skin patch, check chroma, levels and clipping")
    return dict(angle=math.degrees(math.atan2(cr, cb)), chroma=radius, luma=float(y))


def distance(a, b):
    return abs((a - b + 180) % 360 - 180)


def check(before, after, plan):
    frames, centers = plan["frames"], plan["centers"]
    rx, ry = plan["radius"]
    times, xs, ys = zip(*centers)
    if not (0 <= times[0] <= times[-1] < frames and min(rx, ry) > 0
            and all(a < b for a, b in zip(times, times[1:])) and plan["subject"]):
        raise ValueError("Invalid track or missing face samples")
    issues, samples = [], []
    skin = []
    anchor = None
    reference = plan.get("skin_reference")
    if reference is not None and len({row[0] for row in plan["subject"]}) < 2:
        raise ValueError("Mark skin on multiple frames")
    peak = outside = count = 0
    mean = 0.0
    for i, (a, b) in enumerate(zip(before, after, strict=True)):
        count += 1
        if a.shape != b.shape:
            raise ValueError("Mismatched frame sizes")
        h, w, _ = a.shape
        delta = np.abs(a.astype(np.int16) - b)
        if not times[0] <= i <= times[-1]:
            outside = max(outside, int(delta.max()))
            if delta.any():
                issues.append([i, "outside shot"])
            continue
        x = round(np.interp(i, times, xs))
        y = round(np.interp(i, times, ys))
        left, right = max(0, x-rx), min(w, x+rx)
        top, bottom = max(0, y-ry), min(h, y+ry)
        area = w*h - (right-left)*(bottom-top)
        if left >= right or top >= bottom or area <= 0:
            raise ValueError("Missing subject or background")
        delta[top:bottom, left:right] = 0
        high, avg = int(delta.max()), float(delta.sum() / (3*area))
        peak, mean = max(peak, high), max(mean, avg)
        if high > 8 or avg > 0.5:
            issues.append([i, "spill"])
        if reference is not None and reference[0] == i:
            _, cx, cy, r = reference
            if not (r > 0 and left <= cx-r and cx+r <= right and top <= cy-r and cy+r <= bottom):
                raise ValueError("Reference outside marked region")
            anchor = vector(a[cy-r:cy+r, cx-r:cx+r])
        for frame, cx, cy, r in plan["subject"]:
            if frame != i:
                continue
            if not (r > 0 and left <= cx-r and cx+r <= right and top <= cy-r and cy+r <= bottom):
                raise ValueError("Face patch outside marked region")
            patches = [f[cy-r:cy+r, cx-r:cx+r] for f in (a, b)]
            old, new = [float(p.mean(axis=(0, 1)) @ [.2126, .7152, .0722] / 255)
                        for p in patches]
            samples.append([i, old, new])
            if reference is not None:
                first, last = map(vector, patches)
                skin.append(dict(frame=i, before=first, after=last))
                if abs(new - old) > .01:
                    issues.append([i, "luma drift"])
                if abs(last["chroma"]/first["chroma"] - 1) > .10:
                    issues.append([i, "chroma drift"])
            elif new - old < 0.03:
                issues.append([i, "weak lift"])
            if np.any((patches[1] == 255) & (patches[0] < 255)):
                issues.append([i, "new clipping"])
    if count != frames or len(samples) != len(plan["subject"]):
        raise ValueError("Incomplete proof or samples outside shot")
    if reference is not None:
        if anchor is None:
            raise ValueError("Missing reference frame")
        for row in skin:
            old = distance(row["before"]["angle"], anchor["angle"])
            new = distance(row["after"]["angle"], anchor["angle"])
            if new > old + .5:
                issues.append([row["frame"], "hue farther from reference"])
    return dict(frames=count, samples=samples, background_peak=peak,
                skin=skin, reference=anchor,
                background_max_mean=mean, outside_peak=outside, issues=issues)


def decode(container):
    for frame in container.decode(video=0):
        yield frame.to_ndarray(format="rgb24")


if __name__ == "__main__":
    original, graded, marks = sys.argv[1:]
    with av.open(original) as a, av.open(graded) as b:
        if a.streams.video[0].average_rate != b.streams.video[0].average_rate:
            raise ValueError("Mismatched frame rates")
        report = check(decode(a), decode(b), json.loads(Path(marks).read_text()))
    print(json.dumps(report))
    sys.exit(int(bool(report["issues"])))
