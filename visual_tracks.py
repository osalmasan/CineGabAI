"""Short-lived screen-space tracklets. Never infer identity or intent."""

import numpy as np


def track(samples, kind):
    if len(samples) != 5 or not samples[2]:
        return None

    def area(r):
        return (r[2] - r[0]) * (r[3] - r[1])

    def center(r):
        return (np.array(r[:2]) + r[2:]) / 2

    best = None
    for seed in samples[2]:
        points = {2: center(seed)}
        for direction in (-1, 1):
            old = seed
            for i in (2 + direction, 2 + 2 * direction):
                choices = [
                    r
                    for r in samples[i]
                    if 0.36 * area(old) <= area(r) <= 2.8 * area(old)
                ]
                if not choices:
                    break
                matches = sorted(
                    (float(np.linalg.norm(center(r) - center(old))), j)
                    for j, r in enumerate(choices)
                )
                dist, idx = matches[0]
                if dist > 0.19 or (len(matches) > 1 and matches[1][0] - dist < 0.02):
                    break
                old = choices[idx]
                points[i] = center(old)
        if not {1, 2, 3}.issubset(points):
            continue
        if best is None or (len(points), area(seed)) > best[:2]:
            best = (len(points), area(seed), points)
    if best is None:
        return None
    p = best[2]
    return {
        "kind": kind,
        "position": p[2],
        "velocity": p[3] - p[1],
        "before": float(np.linalg.norm(p[2] - p[1])),
        "after": float(np.linalg.norm(p[3] - p[2])),
        "tail": float(np.linalg.norm(p[4] - p[3])) if 4 in p else None,
    }


def continuity(a, b):
    if not a:
        return 0, []
    cost = 0
    flags = []
    aligned = False
    if b and a["kind"] == b["kind"]:
        gap = float(np.linalg.norm(a["position"] - b["position"]))
        cost += gap * 30
        if gap > 0.32:
            flags.append("subject jump")
        u, v = a["velocity"], b["velocity"]
        if min(np.linalg.norm(u), np.linalg.norm(v)) > 0.035:
            cosine = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v))
            aligned = cosine > 0.6 and gap < 0.22
            if cosine < -0.45:
                cost += 22
                flags.append("subject reversal")
    if (
        a["kind"] == "hand"
        and a["before"] > 0.018
        and a["after"] > 0.018
        and (a["tail"] is None or a["tail"] >= 0.012)
        and not aligned
    ):
        cost += 28
        flags.append("gesture in progress")
    elif (
        a["kind"] == "hand"
        and a["before"] > 0.025
        and a["after"] > 0.018
        and not aligned
        and a["tail"] is not None
        and a["tail"] < 0.012
    ):
        cost += 12
        flags.append("gesture settles after cut")
    return cost, flags


def action(frames):
    """Fallback for subject motion without a reliable face or hand observation."""
    gray = frames[:, ::4, ::4].mean(3)
    diff = np.abs(np.diff(gray, axis=0))
    # Concentrated moving detail. Broad camera motion is not evidence of a gesture.
    points = []
    for d in diff:
        mask = d > max(16, 3 * np.median(d))
        if not 0.008 <= mask.mean() <= 0.24:
            return None
        y, x = np.nonzero(mask)
        h, w = d.shape
        if x.std() / w > 0.20 or y.std() / h > 0.22:
            return None
        points.append([x.mean() / w, y.mean() / h])
    p = np.array(points)
    if np.linalg.norm(np.diff(p, axis=0), axis=1).max() > 0.18:
        return None
    return {"kind": "motion", "position": p[1:3].mean(0), "velocity": p[2] - p[1]}
