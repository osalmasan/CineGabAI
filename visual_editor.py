"""Local continuity evidence. Scores are editorial heuristics, not taste labels."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def rectangles(images, *, bodies=False):
    if sys.platform != "darwin":
        return [None] * len(images)
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, image in enumerate(images):
            paths.append(Path(tmp) / f"{i}.png")
            Image.fromarray(image).save(paths[-1])
        try:
            out = subprocess.run(
                [
                    "swift",
                    Path(__file__).with_name("visual_faces.swift"),
                    *(["--bodies"] if bodies else []),
                    *paths,
                ],
                capture_output=True,
                check=True,
                timeout=35,
            )
            data = json.loads(out.stdout)
            if len(data) == len(paths):
                return data
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return [None] * len(images)


def features(frames, faces):
    gray = frames[:, ::4, ::4].mean(3)
    first, mid, last = gray
    h, w = mid.shape
    edge = abs(np.diff(mid, axis=0))
    strength = edge.mean(1)
    line = (
        float(strength.argmax() / h)
        if strength.max() > max(8, 2 * strength.mean())
        else None
    )
    saliency = edge[:, :-1] + abs(np.diff(mid, axis=1))[:-1]
    focus = [0.5, 0.5]
    if faces:
        x, y, u, v = max(faces, key=lambda f: (f[2] - f[0]) * (f[3] - f[1]))
        focus = [(x + u) / 2, y + 0.4 * (v - y)]
    elif saliency.sum() > 0:
        yy, xx = np.indices(saliency.shape)
        focus = [
            float(np.average(xx, weights=saliency) / w),
            float(np.average(yy, weights=saliency) / h),
        ]

    # Dominant two-dimensional translation only when it explains enough change.
    def error(x, y):
        return abs(
            first[5:-5, 5:-5] - last[5 + y : h - 5 + y, 5 + x : w - 5 + x]
        ).mean()

    loss, x, y = min((error(x, y), x, y) for x in range(-5, 6) for y in range(-5, 6))
    return {
        "faces": faces,
        "focus": focus,
        "line": line,
        "move": [x, y] if loss < 0.8 * error(0, 0) else [0, 0],
    }


def judge(a, b, kind):
    gap = float(np.linalg.norm(np.subtract(a["focus"], b["focus"])))
    offset = abs(a["line"] - b["line"]) if None not in (a["line"], b["line"]) else 0
    reversal = bool(np.dot(a["move"], b["move"]) < 0)
    reasons = []
    penalty = 45 * gap + 30 * offset + 20 * reversal
    if gap > 0.3:
        reasons.append("eye trace jump")
    if offset > 0.23:
        reasons.append("horizontal edge shift")
    if reversal:
        reasons.append("opposed motion")
    faces = [r for s in (a, b) for r in s["faces"] or []]
    missing = any(s["faces"] is None for s in (a, b))
    axes = {"grid": [0, 1], "columns": [0], "rows": [1]}.get(kind, [])
    conflict = any(
        r[k] < line < r[k + 2] for r in faces for k in axes for line in (1 / 3, 2 / 3)
    )
    choice = "clean" if kind == "cut" else "effect"
    if conflict or (faces and kind == "dissolve"):
        reasons.append("face seam" if conflict else "possible double exposure")
        choice = "clean"
        penalty += 90
    elif kind in ("dip", "open-x", "open-y"):
        reasons.append("confirm chapter break" if kind == "dip" else "confirm reveal")
        choice = "review"
    elif reasons or missing:
        choice = "review"
    return {
        "choice": choice,
        "penalty": round(penalty, 2),
        "eye_gap": round(gap, 2),
        "face_check": "unavailable" if missing else "sampled",
        "flags": reasons,
    }
