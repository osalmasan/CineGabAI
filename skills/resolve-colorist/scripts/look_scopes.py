"""Matched Rec.709 render measurements for a portrait look starting at frame zero."""
import json
import sys
from pathlib import Path

import av
import numpy as np

from window_check import decode, distance, vector


def waveform(rgb):
    y = rgb @ np.array([.2126, .7152, .0722], dtype=np.float32)
    levels = np.percentile(y, [1, 50, 99]) / 255
    return dict(levels=levels.tolist(), clipped=float((rgb == 255).any(axis=2).mean()),
                black=float((rgb.max(axis=2) == 0).mean()))


def compare(before, after, plan):
    end = plan["end"]
    if not 0 < end <= plan["frames"]:
        raise ValueError("Invalid shot range")
    marks = {}
    for key in ("neutral", "subject"):
        if len({row[0] for row in plan[key]}) < 2:
            raise ValueError("Mark neutral and skin patches on multiple frames")
        for frame, x, y, r in plan[key]:
            if not 0 <= frame < end:
                raise ValueError("Patch outside shot")
            marks.setdefault(frame, []).append((key, x, y, r))
    issues = []
    report = dict(issues=issues, waveform=[], parade=[], vectorscope=[], frames=0)
    changed = False
    for i, (a, b) in enumerate(zip(before, after, strict=True)):
        report["frames"] += 1
        if a.shape != b.shape:
            raise ValueError("Frame dimensions differ")
        if i >= end:
            if not np.array_equal(a, b):
                issues.append([i, "outside shot"])
            continue
        changed |= not np.array_equal(a, b)
        old, new = waveform(a), waveform(b)
        report["waveform"].append(dict(frame=i, before=old, after=new))
        if new["clipped"] - old["clipped"] > .0005:
            issues.append([i, "channel clipping"])
        if new["black"] - old["black"] > .0005:
            issues.append([i, "black crush"])
        if abs(new["levels"][1] - old["levels"][1]) > .05:
            issues.append([i, "midpoint shift"])
        h, w = a.shape[:2]
        for key, x, y, r in marks.get(i, []):
            if not (0 < r <= min(x, y, w-x, h-y)):
                raise ValueError("Invalid patch")
            patches = [f[y-r:y+r, x-r:x+r] for f in (a, b)]
            if key == "neutral":
                rgb = np.array([p.mean(axis=(0,1)) for p in patches]) / 255
                if rgb.min() < .08 or rgb.max() > .92 or np.ptp(rgb[0]) > .10:
                    raise ValueError("Check neutral reference and light")
                report["parade"].append(dict(frame=i, before=rgb[0].tolist(),
                                             after=rgb[1].tolist()))
                if np.ptp(rgb[1]-rgb[0]) > .02:
                    issues.append([i, "neutral drift"])
            else:
                first, last = map(vector, patches)
                report["vectorscope"].append(dict(frame=i, before=first, after=last))
                if distance(first["angle"], last["angle"]) > 2:
                    issues.append([i, "skin hue"])
                if abs(first["luma"] - last["luma"]) > .01:
                    issues.append([i, "skin luma"])
                if abs(last["chroma"]/first["chroma"] - 1) > .05:
                    issues.append([i, "skin chroma"])
    if report["frames"] != plan["frames"]:
        raise ValueError("Incomplete proof")
    if not changed:
        issues.append([0, "no visible change"])
    return report


if __name__ == "__main__":
    original, graded, marks = sys.argv[1:]
    with av.open(original) as a, av.open(graded) as b:
        streams = [c.streams.video[0] for c in (a, b)]
        if streams[0].average_rate != streams[1].average_rate or any(
                s.codec_context.colorspace != 1 or s.codec_context.color_range != 1 for s in streams):
            raise ValueError("Use matched video-range Rec.709 proofs")
        result = compare(decode(a), decode(b), json.loads(Path(marks).read_text()))
    print(json.dumps(result))
    sys.exit(int(bool(result["issues"])))
