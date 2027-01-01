"""Quality-first crop planning, diagnostic alpha refinement and matched selection."""

from hashlib import sha256
from math import ceil, isfinite, sqrt
from pathlib import Path
from tempfile import NamedTemporaryFile

from adaptive_mask import CropPlan
from resolve_edition import current


def plan_shot(plan, landmarks, *, budget=6400000, margin=24, lead=1):
    """Predict from measured motion. Protect visible bottom-left pixel landmarks."""
    W, H = plan.frame
    if not plan.boxes or budget < 256 or margin < 0 or not 0 <= lead <= 3:
        raise ValueError("Invalid crop policy")
    if any(i < 0 or i >= len(plan.boxes) for i in landmarks):
        raise ValueError("Landmark outside shot")
    required = []
    for i, (x, y, w, h) in enumerate(plan.boxes):
        l, b, r, t = x, y, x + w, y + h
        for u, v in landmarks.get(i, ()):
            if not (0 <= u < W and 0 <= v < H):
                raise ValueError("Re-anchor lost detail")
            l, b = min(l, u - margin), min(b, v - margin)
            r, t = max(r, u + margin), max(t, v + margin)
        required.append((max(0, l), max(0, b), min(W, r), min(H, t)))

    w = min(W, ceil(max(r - l for l, b, r, t in required)) + 2 * margin)
    h = min(H, ceil(max(t - b for l, b, r, t in required)) + 2 * margin)
    boxes = []
    for i, (l, b, r, t) in enumerate(required):
        x, y, sw, sh = plan.boxes[i]
        px, py = plan.boxes[max(0, i - 1)][:2]
        left = round(x + (sw - w) / 2 + lead * (x - px))
        bottom = round(y + (sh - h) / 2 + lead * (y - py))
        x = max(0, ceil(r - w), min(left, W - w, int(l)))
        y = max(0, ceil(t - h), min(bottom, H - h, int(b)))
        boxes.append((x, y, w, h))
    ratio = min(sqrt(budget / (w * h)), max(1.25, 1536 / min(w, h)))
    size = tuple(int(n * ratio) // 2 * 2 for n in (w, h))
    if min(size) < 2:
        raise ValueError("Insufficient budget")
    return CropPlan(plan.frame, size, tuple(boxes))


def refine(mattes, offsets, details):
    """Second pass on trusted foreground cores, then aligned, edge-only stabilization."""
    import numpy as np

    a = np.asarray(mattes)
    if a.ndim != 3 or len(a) != len(offsets) or a.dtype != np.uint8 or len(a) < 3:
        raise ValueError("Expected aligned alpha8 sequence")
    a = a.copy()
    _, H, W = a.shape
    for i, boxes in details.items():
        for x, y, w, h in boxes:
            if not (0 <= i < len(a) and 0 <= x < x + w <= W and 0 <= y < y + h <= H):
                raise ValueError("Invalid visible core")
            a[i, y : y + h, x : x + w] = 255
    out = a.copy()
    for i in range(1, len(a) - 1):
        x, y = offsets[i]
        shifts = [
            (round(y - offsets[j][1]), round(x - offsets[j][0])) for j in (i - 1, i + 1)
        ]
        if max(abs(s) for pair in shifts for s in pair) > min(H, W) * 0.1:
            continue
        before, after = [
            np.roll(a[j], shift, (0, 1)) for j, shift in zip((i - 1, i + 1), shifts)
        ]
        mid = a[i]
        edge = np.zeros_like(mid, bool)
        edge[:, 1:] |= (mid[:, 1:] >= 128) != (mid[:, :-1] >= 128)
        edge[:, :-1] |= edge[:, 1:]
        diff = (mid[1:] >= 128) != (mid[:-1] >= 128)
        edge[1:] |= diff
        edge[:-1] |= diff
        edge[[0, -1], :] = False
        edge[:, [0, -1]] = False
        for dy, dx in shifts:
            if dy > 0:
                edge[:dy] = False
            if dy < 0:
                edge[dy:] = False
            if dx > 0:
                edge[:, :dx] = False
            if dx < 0:
                edge[:, dx:] = False
        for u, v, w, h in details.get(i, ()):
            edge[v : v + h, u : u + w] = False
        # A drifting motion estimate must not introduce a new one-frame hole.
        agree = np.abs(before.astype("int16") - after) < 16
        agree &= (before >= 128) == (a[i - 1] >= 128)
        agree &= (after >= 128) == (a[i + 1] >= 128)
        out[i] = np.where(
            edge & agree, (mid.astype("uint16") + before + after) // 3, mid
        )
    return out


def choose(standard, adaptive, retry, *, minimum=0.7):
    """Retry once on failure or low confidence. Return a recommendation, never an edit."""
    if current().choose("magic_mask") != "magic_mask" or not 0 <= minimum <= 1:
        raise ValueError("Require Studio and a valid confidence floor")
    scores = {}

    def add(name, r):
        if (
            not {"miss", "spill", "drift"}.issubset(r["limits"])
            or not all(isfinite(x) and x >= 0 for x in r["limits"].values())
            or not r["reference"]
            or r["reference"] != standard["reference"]
            or not r["frames"]
            or len(r["frames"]) != len(standard["frames"])
            or r["limits"] != standard["limits"]
        ):
            raise ValueError("Unmatched evidence")
        worst = 0
        for row in r["frames"]:
            for key, limit in r["limits"].items():
                if (
                    key not in row
                    and key not in ("gain", "loss")
                    and not key.startswith("miss.")
                ):
                    raise ValueError("Incomplete score")
                v = row.get(key, 0)
                if v is None or not isfinite(v) or v < 0:
                    worst = 1
                else:
                    worst = max(worst, v / max(limit, 1e-9))
        scores[name] = 0 if r["reasons"] else max(0, 1 - worst)

    add("standard", standard)
    add("adaptive", adaptive)
    if retry and (not scores["adaptive"] or scores["adaptive"] < minimum):
        add("escalated", retry())
    best = max(scores, key=scores.get)
    return {
        "winner": best if scores[best] >= minimum and scores[best] > 0 else None,
        "confidence": scores,
    }


def exr_frames(folder, identity, keys, read):
    """One private folder per candidate. Atomic content-checked gray float EXRs."""
    from fractions import Fraction

    import av
    import numpy as np

    if not identity or not keys or not all(keys):
        raise ValueError("Missing revisions")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(len(keys)):
        stamp = sha256(
            repr((identity, i, keys[max(0, i - 1) : i + 2])).encode()
        ).hexdigest()
        file = folder / f"{i:08}.exr"
        meta = file.with_suffix(".stamp")
        if meta.is_file() and file.is_file():
            data = file.read_bytes()
            if meta.read_text() == stamp + sha256(data).hexdigest():
                frame = av.CodecContext.create("exr", "r").decode(av.Packet(data))[0]
                yield np.rint(frame.to_ndarray() * 255).astype("uint8")
                continue
        a = read(i)
        if a.ndim != 2 or a.dtype != np.uint8:
            raise ValueError("Need alpha8")
        c = av.CodecContext.create("exr", "w")
        c.height, c.width = a.shape
        c.pix_fmt = "grayf32le"
        c.time_base = Fraction(1, 1)
        data = bytes(
            c.encode(
                av.VideoFrame.from_ndarray(
                    a.astype("float32") / 255, format="grayf32le"
                )
            )[0]
        )
        with NamedTemporaryFile(dir=folder, delete=False) as f:
            f.write(data)
        Path(f.name).replace(file)
        meta.write_text(stamp + sha256(data).hexdigest())
        yield a


def escalate(plan, budget=11059200):
    """Increase canvas resolution without changing the tracked region or source seed."""
    w, h = plan.size
    ratio = min(2, sqrt(budget / (w * h)))
    size = tuple(int(n * ratio) // 2 * 2 for n in (w, h))
    if size[0] <= w or size[1] <= h:
        raise ValueError("Insufficient budget for higher quality")
    return CropPlan(plan.frame, size, plan.boxes)


def protect(frames, regions, *, radius=3):
    """Follow each independently confirmed, visible limb or object. Stop on occlusion."""
    from roto import track

    if not regions or radius < 1:
        raise ValueError("Need visible detail anchors")
    result = {}
    previous = None
    centers = [(x + w / 2, y + h / 2) for x, y, w, h in regions]
    for i, frame in enumerate(frames):
        result[i] = []
        for k, (_, _, w, h) in enumerate(regions):
            x, y = centers[k]
            if previous is not None:
                box = round(x - w / 2), round(y - h / 2), w, h
                x, y = map(float, track(previous, frame, [(x, y)], box, "point")[0])
                centers[k] = (x, y)
            if not (
                radius <= x <= frame.shape[1] - radius
                and radius <= y <= frame.shape[0] - radius
            ):
                raise ValueError("Detail left frame")
            result[i].append(
                (round(x) - radius, round(y) - radius, 2 * radius, 2 * radius)
            )
        previous = frame
    if not result:
        raise ValueError("Missing source")
    return result


def assess(
    plan,
    standard,
    prepare,
    score,
    details,
    offsets,
    folder,
    identity,
    keys,
    *,
    minimum=0.7,
    budget=11059200,
):
    """Evaluate matched diagnostics. prepare(plan) lazily provides a guarded alpha reader.

    Fallback and retry decisions are evidence only. The caller owns the live
    selection and recheck. Never substitute diagnostic EXRs into a timeline.
    """
    import numpy as np

    if (
        current().choose("magic_mask") != "magic_mask"
        or not identity
        or not all(keys)
        or not 0 <= minimum <= 1
    ):
        raise ValueError("Require Studio evidence and source revision")
    count = len(keys)
    if (
        count < 3
        or count != len(plan.boxes)
        or count != len(offsets)
        or count != len(standard["frames"])
    ):
        raise ValueError("Unmatched frame range")
    if any(i < 0 or i >= count for i in details):
        raise ValueError("Invalid detail range")
    reports = {}

    def trial(name, candidate):
        revisions = [
            (keys[i], candidate.boxes[i], offsets[i], details.get(i, ()))
            for i in range(count)
        ]
        reader = None
        from functools import lru_cache

        @lru_cache(maxsize=3)
        def raw(i):
            nonlocal reader
            if reader is None:
                reader = prepare(candidate)
            return reader(i)

        def process(i):
            start = max(0, min(i - 1, count - 3))
            span = range(start, start + 3)
            triple = np.stack([raw(j) for j in span])
            local = {j - start: details[j] for j in span if j in details}
            return refine(triple, offsets[start : start + 3], local)[i - start]

        masks = list(
            exr_frames(
                Path(folder) / name, (identity, candidate.size), revisions, process
            )
        )
        reports[name] = score(masks)
        return reports[name]

    first = trial("adaptive", plan)
    try:
        higher = escalate(plan, budget)
    except ValueError:
        higher = None
    retry = (lambda: trial("escalated", higher)) if higher else None
    return {**choose(standard, first, retry, minimum=minimum), "reports": reports}


def activate(decision, apply, recheck, restore):
    """Apply a native candidate on an authorized copy. Caller guards every callback."""
    winner = decision["winner"]
    if current().choose("magic_mask") != "magic_mask":
        raise ValueError("Studio required")
    if (
        winner not in ("standard", "adaptive", "escalated")
        or not 0 < decision["confidence"][winner] <= 1
    ):
        raise RuntimeError("Hold for independent repair")
    try:
        apply(winner)
        if recheck() is not True:
            raise RuntimeError("Live branch differs from approved evidence")
    except BaseException:
        restore()
        raise
    return winner


def group_plan(
    frame, subject, tracks, *, scale=1, padding=0.17, margin=48, budget=6400000
):
    """Follow the consensus of independently tracked subject landmarks in preview pixels."""
    from statistics import median

    W, H = frame
    sx, sy, sw, sh = subject
    if (
        not tracks
        or len(tracks[0]) < 3
        or type(scale) != int
        or scale < 1
        or not 0 <= padding <= 1
        or not 0 <= sx < sx + sw <= W
        or not 0 <= sy < sy + sh <= H
    ):
        raise ValueError("Require a valid subject and at least three feature paths")
    w = min(W, ceil(sw * (1 + 2 * padding)))
    h = min(H, ceil(sh * (1 + 2 * padding)))
    boxes = []
    landmarks = {}
    for i, row in enumerate(tracks):
        if len(row) != len(tracks[0]) or any(
            not (0 <= x < W and 0 <= y < H) for x, y in row
        ):
            raise ValueError("Re-anchor lost tracks")
        dx, dy = [median(a[k] - b[k] for a, b in zip(row, tracks[0])) for k in (0, 1)]
        left = max(0, min(W - w, round(sx + dx - (w - sw) / 2)))
        top = max(0, min(H - h, round(sy + dy - (h - sh) / 2)))
        boxes.append((left * scale, (H - top - h) * scale, w * scale, h * scale))
        landmarks[i] = [
            (u * scale, min(H * scale - 1, (H - v) * scale)) for u, v in row
        ]
    base = CropPlan((W * scale, H * scale), (w * scale, h * scale), tuple(boxes))
    return plan_shot(base, landmarks, budget=budget, margin=margin)
