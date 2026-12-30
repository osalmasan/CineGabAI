"""Detect transitions with coherent geometry or a shared exposure curve."""

import numpy as np


def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def curves(frames, times):
    n, h, w, _ = frames.shape
    visible = frames.max(3) > 23
    used = set()
    result = []

    def add(kind, start, end, curve):
        span = range(start, end)
        if not used.isdisjoint(span) or times[end - 1] - times[start] > 1.6:
            return
        used.update(span)
        result.append(
            {
                "kind": kind,
                "start": int(start),
                "end": int(end),
                "box": [0, 0, w, h],
                "curve": np.round(curve, 4).tolist(),
                "ticks": np.round(times[start:end] - times[start], 5).tolist(),
            }
        )

    for axis, label in [(1, "open-x"), (2, "open-y")]:
        stripes = visible.mean(axis) > 0.24
        width = stripes.shape[1]
        edges = stripes.argmax(1)
        far = stripes[:, ::-1].argmax(1)
        ratio = stripes.mean(1)
        centered = (abs(edges - far) < width * 0.065) & (
            (width - edges - far) / width - ratio < 0.08
        )
        for start, end in runs(centered & (ratio > 0.01) & (ratio < 0.97)):
            if (
                start == 0
                or end == n
                or end - start < 4
                or ratio[start - 1] > 0.05
                or ratio[end] < 0.94
            ):
                continue
            curve = np.r_[ratio[start:end], 1.0]
            if np.min(np.diff(curve)) >= -0.015 and curve[0] < 0.26:
                add(label, start, end + 1, np.maximum.accumulate(curve))
    # Test monotone blends against both endpoints. Exclude changes in exposure alone.
    small = frames[:, ::6, ::6].astype("f").reshape(n, -1)
    delta = np.abs(np.diff(small, axis=0)).mean(1)
    for a, b in runs(delta > 1.4):
        if not 5 <= b - a <= 48:
            continue
        clip = small[a : b + 1]
        x, y = clip[0], clip[-1]
        v = y - x
        if abs(v).mean() < 22 or v.std() < 14:
            continue
        middle = int(clip.mean(1).argmin())
        if (
            2 <= middle <= b - a - 2
            and clip[middle].mean() < 9
            and min(x.mean(), y.mean()) > 35
        ):
            left = clip[: middle + 1] @ x / (x @ x)
            right = clip[middle:] @ y / (y @ y)
            if np.diff(left).max() > 0.02 or np.diff(right).min() < -0.02:
                continue
            fit = np.vstack((left[:-1, None] * x, right[:, None] * y))
            if abs(clip - fit).mean() < 7:
                add(
                    "dip",
                    a + 1,
                    b + 1,
                    np.r_[-left[1:middle], 0, right[1:]].clip(-1, 1),
                )
        else:
            mix = ((clip - x) @ v) / (v @ v)
            if np.min(np.diff(mix)) < 0.012 or abs(
                clip - x - mix[:, None] * v
            ).mean() > min(7, 0.14 * abs(v).mean()):
                continue
            if np.mean(v > 10) > 0.1 and np.mean(v < -10) > 0.1:
                add("dissolve", a + 1, b + 1, mix[1:].clip(0, 1))
    return result


def transfer(a, b, event):
    kind = event["kind"]
    if kind == "cut":
        return np.concatenate((a[:7], b[7:]))
    ticks = np.array(event["ticks"])
    t = (np.arange(len(a)) - 7) / 30
    curve = np.interp(
        t, ticks, event["curve"], left=-1 if kind == "dip" else 0, right=1
    )
    if kind.startswith("open-"):
        axis = 2 if kind == "open-x" else 1
        length = a.shape[axis]
        rad = abs((np.arange(length) + 0.5) * 2 / length - 1)
        mask = curve[:, None] > rad
        return np.where(
            mask[:, None, :, None] if axis == 2 else mask[:, :, None, None], b, a
        )
    weight = curve.astype("f")[:, None, None, None]
    first = np.maximum(0, -weight) if kind == "dip" else 1 - weight
    return np.rint(first * a + np.maximum(0, weight) * b).clip(0, 255).astype("uint8")
