"""Evidence for aligned SDR comparisons. All numeric image inputs use RGB 0–255."""

from itertools import groupby, pairwise

import numpy as np


def boundaries(report, lock):
    if lock is None:
        return report.get("cuts", [])
    if (
        not report.get("sha256")
        or report["sha256"] != lock.get("proof_hash")
        or report["frames"] != lock.get("frames")
    ):
        raise ValueError("Edit evidence belongs to a different proof")
    cuts = [r["frame"] for r in lock["cuts"]]
    if (
        any(type(t) is not int or not 0 < t < report["frames"] for t in cuts)
        or sorted(set(cuts)) != cuts
    ):
        raise ValueError("Invalid locked cuts")
    return cuts


def bias(rgb, *, source=None, intent=None):
    """Screen weakly colored shadows across the image. Never assume a neutral."""
    pixels = rgb[::2, ::2].astype(np.float32)
    level = pixels.mean(2)
    valid = (level > 30) & (level < 110) & (np.ptp(pixels, axis=2) < 32)
    if valid.mean() < 0.2:
        return None
    r, g, b = pixels[valid].T
    for sign, name in ((1, "magenta"), (-1, "green")):
        if (np.minimum(sign * (r - g), sign * (b - g)) >= 6).mean() >= 0.6:
            if source is None:
                return name
            original = source[::2, ::2].astype(np.float32)
            # A new shift across the image outweighs the original lighting.
            delta = pixels - original
            change = sign * ((delta[..., 0] + delta[..., 2]) / 2 - delta[..., 1])
            if np.median(change) >= 5:
                return name
            if name == intent:
                return None
            # A colored object or foliage may dominate shadow counts without
            # affecting the rest of the shot. Require broad spatial support.
            agrees = (
                valid
                & (sign * (pixels[..., 0] - pixels[..., 1]) >= 6)
                & (sign * (pixels[..., 2] - pixels[..., 1]) >= 6)
            )
            for axis in (0, 1):
                if not all(
                    part.size and part.mean() >= 0.08
                    for part in np.array_split(agrees, 3, axis=axis)
                ):
                    return None
            return name
    return None


def sustained(values, cuts, hold):
    events = []
    for lo, hi in zip([0, *cuts], [*cuts, len(values)]):
        for label, group in groupby(values[lo:hi]):
            size = sum(1 for _ in group)
            if label and size >= hold:
                events.append({"start": lo, "end": lo + size, "bias": label})
            lo += size
    return events


def secondary(source, render, box):
    """Check a below-chin candidate only where color agrees with visible cheek pixels."""
    x, y, right, bottom = box
    w = right - x
    mid = (x + right) // 2
    band = np.s_[bottom : bottom + (bottom - y) // 2, mid - w // 4 : mid + w // 4]
    cheek = source[
        y + (bottom - y) // 2 : bottom - (bottom - y) // 5, x + w // 5 : right - w // 5
    ]
    if not cheek.size:
        return None
    ref = np.median(cheek.reshape(-1, 3), axis=0)
    if ref[0] - ref[2] < 14 or min(ref) < 20 or max(ref) > 245:
        return None
    a, b = source[band].astype(float), render[band].astype(float)
    mask = (abs(a - ref).max(2) < 32) & (a[..., 0] - a[..., 2] > 12)
    if mask.sum() < max(48, mask.size * 0.35):
        return None
    delta = np.median((b - a)[mask], axis=0)
    return {
        "status": "review" if np.ptp(delta) > 12 else "stable",
        "pixels": int(mask.sum()),
        "delta": delta.round(2).tolist(),
    }


def match(anchor, sample):
    """Compare measured RGB of a marked common surface, never whole-shot medians."""
    if (
        not all(
            anchor.get(k) and anchor[k] == sample.get(k) for k in ("light", "subject")
        )
        or not anchor.get("camera")
        or not sample.get("camera")
        or anchor["camera"] == sample["camera"]
    ):
        return {"status": "hold"}
    rgb = np.asarray([anchor.get("rgb"), sample.get("rgb")], dtype=float)
    if rgb.shape != (2, 3) or not ((rgb > 8) & (rgb < 247)).all():
        return {"status": "hold"}
    delta = rgb[1] - rgb[0]
    review = np.ptp(delta) > 8 or abs(delta.mean()) > 5
    return {"status": "review" if review else "stable", "delta": delta.tolist()}


def correct(source, render, kind):
    """Bounded trial on an aligned frame. Preserve texture and unaffected pixels."""
    a, b = source.astype(np.float32), render.astype(np.float32)
    if a.shape != b.shape or np.std((a - b).mean(2)) > 12:
        raise ValueError("Unaligned trial")
    if kind in ("exposure_step", "balance_drift"):
        delta = np.median((a - b)[::6, ::6], axis=(0, 1))
        shift = delta.mean() if kind == "exposure_step" else delta - delta.mean()
        return np.clip(b + np.clip(shift, -24, 24), 0, 255)
    if kind not in ("local_chroma_loss", "reduced_chroma", "color_loss"):
        raise ValueError("Unsupported trial")
    # Replace only lost chroma, retaining the proof's brightness and intact colors.
    ac, bc = (v - v.mean(axis=2, keepdims=True) for v in (a, b))
    loss = np.ptp(a, axis=2) - np.ptp(b, axis=2)
    weight = np.clip((loss - 3) / 10, 0, 1)[..., None]
    return np.clip(b + weight * np.clip(ac - bc, -80, 80), 0, 255)


def check_tags(tags):
    if tuple(tags) != (1, 1, 1, 1):
        raise ValueError("Expected explicitly tagged limited BT.709")


def patch(rgb, mark):
    """Median of a manually identified common surface at the selected frame."""
    x, y, r, b = mark["box"]
    if not (
        0 <= x < r <= rgb.shape[1]
        and 0 <= y < b <= rgb.shape[0]
        and (r - x) * (b - y) >= 64
    ):
        raise ValueError("Invalid reference patch")
    pixels = rgb[y:b, x:r].reshape(-1, 3)
    return dict(mark, rgb=np.median(pixels, axis=0).tolist())


def compare_marks(paths, marks):
    import av

    from color_consistency import encoding

    if len(paths) != 2 or not marks:
        raise ValueError("Require two camera proofs and marks")
    if isinstance(marks[0], list):
        if any(len(pair) != 2 for pair in marks):
            raise ValueError("Supply paired camera marks")
        pairs = []
        for path, side in zip(paths, zip(*marks, strict=True), strict=True):
            encoding(path)
            by_frame = {}
            samples = [None] * len(side)
            for n, mark in enumerate(side):
                by_frame.setdefault(mark["frame"], []).append((n, mark))
            with av.open(str(path)) as c:
                for i, f in enumerate(c.decode(video=0)):
                    if i in by_frame:
                        image = f.to_ndarray(format="rgb24")
                        for n, mark in by_frame.pop(i):
                            samples[n] = patch(image, mark)
                    if not by_frame:
                        break
            if by_frame:
                raise ValueError("Missing matching samples")
            pairs.append(samples)
        readings = list(zip(*pairs, strict=True))
        return dict(samples=readings, **series(readings))
    readings = []
    for path, mark in zip(paths, marks, strict=True):
        encoding(path)
        with av.open(str(path)) as c:
            frame = next(
                (f for i, f in enumerate(c.decode(video=0)) if i == mark["frame"]), None
            )
            if frame is None:
                raise ValueError("Missing marked frame")
            readings.append(patch(frame.to_ndarray(format="rgb24"), mark))
    return dict(samples=readings, **match(*readings))


def skin_patch(source, render, mark):
    if (
        source.shape != render.shape
        or mark.get("validated") is not True
        or mark.get("region") not in ("face", "neck", "arm", "hand")
    ):
        return {"status": "hold"}
    a, b = (np.array(patch(im, mark)["rgb"]) for im in (source, render))
    if np.ptp(a) < 10 or min(a) < 8 or max(a) > 247:
        return {"status": "hold"}
    delta = b - a
    return {
        "region": mark["region"],
        "delta": delta.tolist(),
        "status": "review"
        if np.ptp(delta) > 12 or abs(delta.mean()) > 10
        else "stable",
    }


def compare_skin(source, proof, marks):
    from fractions import Fraction

    import av

    from color_consistency import encoding

    if not marks or Fraction(encoding(source)) != Fraction(encoding(proof)):
        raise ValueError("Require skin marks and matched SDR cadence")
    result = []
    with av.open(str(source)) as a, av.open(str(proof)) as b:
        for i, (left, right) in enumerate(
            zip(a.decode(video=0), b.decode(video=0), strict=True)
        ):
            if left.pts * left.time_base != right.pts * right.time_base:
                raise ValueError("Differing skin reference times")
            for mark in marks.get(str(i), []):
                r = skin_patch(
                    left.to_ndarray(format="rgb24"),
                    right.to_ndarray(format="rgb24"),
                    mark,
                )
                result.append(dict(frame=i, **r))
    if not result or len(result) != sum(map(len, marks.values())):
        raise ValueError("Missing skin samples")
    return result


def series(pairs):
    """Compare distinct shared surfaces at repeated corresponding instants."""
    held = {"status": "hold"}
    seen = set()
    groups = {}
    route = None
    times = {}
    for left, right in pairs:
        identity = left.get("camera"), right.get("camera"), left.get("light")
        if route is not None and route != identity:
            return held
        route = identity
        finding = match(left, right)
        if finding["status"] == "hold":
            return held
        i, j = left.get("frame"), right.get("frame")
        if any(type(t) is not int or t < 0 for t in (i, j)):
            return held
        key = left["subject"]
        if (key, i) in seen or times.setdefault(i, j) != j:
            return held
        seen.add((key, i))
        groups.setdefault(key, []).append(finding["delta"])
    order = [times[k] for k in sorted(times)]
    if (
        len(order) < 3
        or len(groups) < 3
        or any(a >= b for a, b in pairwise(order))
        or any(len(v) != len(order) for v in groups.values())
    ):
        return held
    values = np.array(list(groups.values()))
    medians = np.median(values, axis=1)
    # An occlusion or unstable patch must not become a camera trim.
    if np.max(np.abs(values - medians[:, None, :])) > 12:
        return held
    center = np.median(medians, axis=0)
    outliers = np.ptp(medians, axis=1) > 8
    review = outliers | (np.abs(medians.mean(axis=1)) > 5)
    return {
        "status": "review" if review.any() else "stable",
        "instants": len(order),
        "delta": center.tolist(),
        "surfaces": dict(zip(groups, medians.tolist(), strict=True)),
        "coherent": bool(np.max(abs(medians - center)) <= 8),
    }
