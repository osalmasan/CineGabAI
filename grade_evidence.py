"""Source-relative color prompts. Values use decoded RGB, not grading scopes."""

import numpy as np

from skin_review import Y, surround


def cheeks(source, render, box):
    """Compare corresponding pixels after accounting for the local background grade."""
    x, y, r, b = box
    left, top, right, bottom = surround(source, box)
    step = max(1, (right - left) // 96)
    yy, xx = np.ogrid[top:bottom:step, left:right:step]
    outside = (xx < x) | (xx >= r) | (yy < y) | (yy >= b)
    a, z = [
        image[top:bottom:step, left:right:step][outside].astype(float)
        for image in (source, render)
    ]
    if len(a) < 64 or np.std((z - a) @ Y) > 10:
        return {"kind": "unavailable", "reason": "weak or misaligned surround"}

    # Predict the local RGB change from the ring. Ridge regularization keeps a
    # near-neutral surround from extrapolating a large correction to skin.
    center = a.mean(axis=0)
    design = a - center
    shift = z - a
    slopes = np.linalg.solve(design.T @ design + np.eye(3) * len(a), design.T @ shift)
    offset = shift.mean(axis=0)
    residual = shift - offset - design @ slopes
    noise = float(np.median(np.abs(residual)))
    w, h = r - x, b - y

    def measure(start, end, top, bottom):
        patch = np.s_[
            y + int(top * h) : y + int(bottom * h),
            x + int(start * w) : x + int(end * w),
        ]
        before, after = [
            im[patch].reshape(-1, 3).astype(float) for im in (source, render)
        ]
        valid = (
            (before @ Y > 20) & (before.max(axis=1) < 248) & (after.max(axis=1) < 248)
        )
        if valid.sum() < 32 or valid.mean() < 0.5:
            return {"reason": "clipped or dark cheeks"}
        before, after = before[valid], after[valid]
        if np.std((before - after) @ Y) > 6:
            return {"reason": "cheek structure mismatch"}
        orig, final = before.mean(axis=0), after.mean(axis=0)
        expected = orig + offset + (orig - center) @ slopes
        # Compare chroma at equal level so a neutral exposure change is not
        # interpreted as selective desaturation.
        expected *= (final @ Y) / max(1, expected @ Y)
        observed = float(np.ptp(final))
        baseline = float(np.ptp(expected))
        return {
            "source": round(float(np.ptp(orig)), 2),
            "render": round(observed, 2),
            "expected": round(baseline, 2),
            "loss": round(baseline - observed, 2),
        }

    sides = [measure(a, b, 0.52, 0.71) for a, b in ((0.14, 0.38), (0.62, 0.86))]
    for side in sides:
        if "reason" in side:
            return {"kind": "unavailable", **side}
    local = all(
        side["expected"] >= 4
        and side["loss"] >= max(0.7, noise, 0.10 * side["expected"])
        and side["render"] < side["source"]
        for side in sides
    )
    # An off-center detection can dilute a local correction with unchanged
    # edge pixels. Require corroboration on both inner patches above noise.
    inner = []
    if not local and min(w, h) >= 64:
        inner = [measure(a, b, 0.51, 0.64) for a, b in ((0.30, 0.40), (0.60, 0.70))]
        local = all(
            "reason" not in side
            and side["expected"] >= 8
            and side["loss"] >= max(2, 2 * noise, 0.12 * side["expected"])
            and side["render"] < side["source"]
            for side in inner
        )
    return {
        "kind": "local_chroma_loss" if local else "measured",
        "sides": sides,
        "inner": inner,
        "surround_shift": offset.round(2).tolist(),
        "surround_error": round(noise, 2),
    }


def regional_difference(source, render):
    """Mean render minus source in four quadrants of the analysis image."""
    h, w = source.shape[:2]
    delta = render.astype(np.float32) - source
    return delta.reshape(2, h // 2, 2, w // 2, 3).mean((1, 3)).reshape(4, 3)


def _segment(data, first, hold):
    level = data @ Y
    balance = data[:, :, 0] - data[:, :, 2]
    # Require a persistent offset and a single abrupt edge in most quadrants.
    for i in np.flatnonzero(np.abs(np.diff(np.median(level, axis=1))) >= 2) + 1:
        if i < hold or i + hold > len(data):
            continue
        left, right = level[i - hold : i], level[i : i + hold]
        jump = np.median(right, axis=0) - np.median(left, axis=0)
        value = float(np.median(jump))
        stable = (np.std(left, axis=0) < 1.2) & (np.std(right, axis=0) < 1.2)
        edge = level[i] - level[i - 1]
        agrees = (jump * np.sign(value) > 1.5) & (edge * np.sign(value) > 1.5)
        if abs(value) >= 2.5 and (stable & agrees).sum() >= 3:
            yield {
                "kind": "exposure_step",
                "start": int(first + i),
                "end": int(first + i + hold),
                "level_change": round(value, 2),
            }

    # Sliding windows also detect gradual drift inside long continuous takes.
    width = min(hold * 4, len(data))
    if width < hold * 3:
        return
    last = None
    for start in sorted(
        set(range(0, len(data) - width + 1, hold)) | {len(data) - width}
    ):
        window = balance[start : start + width]
        trend = np.median(window, axis=1)
        change = window[-(hold // 2) :].mean(0) - window[: hold // 2].mean(0)
        amount = float(np.median(change))
        if abs(amount) < 4 or (change * np.sign(amount) > 3).sum() < 3:
            continue
        if np.max(np.abs(np.diff(trend))) > abs(amount) * 0.55:
            continue
        if abs(np.corrcoef(np.arange(width), trend)[0, 1]) < 0.9:
            continue
        if (
            last
            and start + first <= last["end"]
            and amount * last["red_minus_blue"] > 0
        ):
            last["end"] = first + start + width
            if abs(amount) > abs(last["red_minus_blue"]):
                last["red_minus_blue"] = round(amount, 2)
        else:
            last = {
                "kind": "balance_drift",
                "start": first + start,
                "end": first + start + width,
                "red_minus_blue": round(amount, 2),
            }
            yield last


def changes(trace, fps, cuts):
    """Split at cuts and skipped frame pairs. Never bridge missing evidence."""
    hold = max(3, round(fps / 4))
    cuts = set(cuts)
    first = 0
    events = []
    for i, row in enumerate([*trace, None]):
        if row is None or i in cuts:
            if i - first >= 2 * hold:
                events.extend(_segment(np.asarray(trace[first:i]), first, hold))
            first = i + int(row is None)
    return sorted(events, key=lambda event: event["start"])
