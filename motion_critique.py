"""Review every within-shot frame interval and both sides of every edit."""

import numpy as np


def flow(part):
    # Phase correlation estimates dominant screen translation. Ignore weak peaks.
    h, w = part.shape[1:]
    window = np.outer(np.hanning(h), np.hanning(w))
    spectrum = np.fft.rfft2((part - part.mean((1, 2), keepdims=True)) * window)
    cross = spectrum[1:] * spectrum[:-1].conj()
    corr = np.fft.irfft2(cross / np.maximum(abs(cross), 1e-7), s=(h, w), axes=(-2, -1))
    flat = corr.reshape(len(corr), -1)
    pos = flat.argmax(1)
    dy, dx = np.divmod(pos, w)
    shifts = np.stack(
        [np.where(dx > w // 2, dx - w, dx), np.where(dy > h // 2, dy - h, dy)], 1
    )
    reliable = (flat.max(1) > 0.13) & (np.linalg.norm(shifts, axis=1) < min(h, w) / 4)
    return shifts, reliable


def local_change(part, shifts, valid):
    # Compare only overlapping pixels after compensating dominant camera motion.
    h, w = part.shape[1:]
    result = np.zeros(len(shifts))
    for k in np.flatnonzero(valid):
        dx, dy = shifts[k]
        old = part[k, max(0, -dy) : h - max(0, dy), max(0, -dx) : w - max(0, dx)]
        new = part[k + 1, max(0, dy) : h - max(0, -dy), max(0, dx) : w - max(0, -dx)]
        diff = abs(old - new)
        fraction = float((diff > max(24, 4 * np.median(diff))).mean())
        if fraction < 0.25:
            result[k] = fraction
    return result


def inspect(gray, lengths):
    if not lengths or min(lengths) < 2 or sum(lengths) != len(gray):
        raise ValueError("Invalid motion timeline")
    flags = []
    tracks = []
    start = 0
    tail = None
    active = False
    for n in lengths:
        part = gray[start : start + n].astype("f")
        delta = abs(np.diff(part, axis=0)).mean((1, 2))
        shifts, ok = flow(part)
        change = local_change(part, shifts, ok)
        if active and ok[:4].all() and np.max(change[:4]) < 0.01:
            flags.append([start, "action interrupted"])
        active = bool(
            len(change) > 8
            and ok[-4:].all()
            and np.median(change[-4:]) > max(0.035, 2 * np.median(change))
        )
        if active and start + n == len(gray):
            flags.append([start + n - 1, "action still moving"])

        def direction(v, valid):
            if valid.sum() < max(2, len(v) * 0.65):
                return None
            return np.median(v[valid], axis=0)

        head = direction(shifts[:6], ok[:6])
        if tail is not None and head is not None and head @ tail < -0.5:
            flags.append([start, "screen reversal"])
        tail = direction(shifts[-6:], ok[-6:])
        # Require real movement before and after a run of frozen frames.
        moving = ok & (np.linalg.norm(shifts, axis=1) >= 1)
        still = (delta < 0.35) & ~moving
        edges = np.flatnonzero(np.diff(np.r_[False, still, False]))
        for a, b in edges.reshape(-1, 2):
            if (
                b - a >= 6
                and a >= 3
                and b + 3 <= len(delta)
                and (
                    min(np.median(delta[a - 3 : a]), np.median(delta[b : b + 3])) > 2
                    or (moving[a - 3 : a].all() and moving[b : b + 3].all())
                )
            ):
                flags.append([int(start + a), "stalled motion"])
                break
        # Sustained alternating translations suggest handheld chatter.
        reversal = (shifts[1:] * shifts[:-1]).sum(1) < -2
        switches = np.flatnonzero(reversal & ok[:-1] & ok[1:])
        if len(switches) >= 3:
            bursts = np.flatnonzero(switches[2:] - switches[:-2] < 8)
            if len(bursts):
                flags.append([int(start + switches[bursts[0]] + 1), "camera jitter"])
        if (
            start + n == len(gray)
            and len(delta) >= 12
            and np.median(delta[-4:]) > max(10, 2.5 * np.median(delta[:-4]))
        ):
            flags.append([start + n - 4, "abrupt finish"])
        tracks.append(
            {
                "start": start,
                "reliable_pairs": int(ok.sum()),
                "pairs": n - 1,
                "peak": int(start + delta.argmax() + 1),
            }
        )
        start += n
    return {
        "frames": len(gray),
        "pairs": len(gray) - len(lengths),
        "joins": len(lengths) - 1,
        "flags": flags,
        "shots": tracks,
    }
