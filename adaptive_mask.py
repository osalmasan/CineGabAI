"""Local moving crops and matched isolation checks for source-linked Fusion work."""

from dataclasses import dataclass
from math import ceil, sqrt

from resolve_edition import current
from roto import track


def route(window, standard=None, adaptive=None):
    """Inputs are verification reasons. None means the next candidate is untested."""
    if window == []:
        return "Power Window"
    edition = current()
    if edition.choose("magic_mask") == "magic_mask":
        if not standard:
            return "Magic Mask"
        if not adaptive:
            return "Adaptive Magic Mask"
    return (
        "Fusion Polygon"
        if edition.choose("polygon") == "polygon"
        else "Manual rotoscoping"
    )


@dataclass(frozen=True)
class CropPlan:
    frame: tuple
    size: tuple
    boxes: tuple  # bottom-left pixel origin, matching Fusion

    def project(self, i, point):
        x, y, w, h = self.boxes[i]
        return ((point[0] - x) / w, (point[1] - y) / h)

    def restore(self, i, uv):
        x, y, w, h = self.boxes[i]
        return (x + w * uv[0], y + h * uv[1])


def follow(frames, anchor, subject, *, budget=2073600, padding=0.25, scale=1):
    """Track gray previews with top-left xywh boxes. Return full source geometry."""
    stream = iter(frames)
    prev = next(stream, None)
    if prev is None or prev.ndim != 2 or type(scale) is not int or scale < 1:
        raise ValueError("Need gray frames and integer scale")
    H, W = prev.shape
    if not 0 <= padding <= 1 or budget < 256:
        raise ValueError("Invalid padding or pixel budget")
    for x, y, w, h in (anchor, subject):
        if min(x, y) < 0 or min(w, h) < 5 or x + w > W or y + h > H:
            raise ValueError("Region outside source")
    sx, sy, sw, sh = subject
    ax, ay, aw, ah = anchor
    if not (sx <= ax and sy <= ay and ax + aw <= sx + sw and ay + ah <= sy + sh):
        raise ValueError("Anchor must be inside subject")
    w = min(W, ceil(sw * (1 + 2 * padding)))
    h = min(H, ceil(sh * (1 + 2 * padding)))
    # One canvas per shot avoids pumping. Aim for 768 pixels on the short subject axis.
    ratio = min(sqrt(budget / (w * h)), max(scale, 768 / min(sw, sh)))
    size = (int(w * ratio) // 2 * 2, int(h * ratio) // 2 * 2)
    if min(size) < 2:
        raise ValueError("Insufficient pixel budget")
    boxes = []
    dx = dy = 0.0
    while True:
        left = max(0, min(W - w, round(sx + dx - (w - sw) / 2)))
        top = max(0, min(H - h, round(sy + dy - (h - sh) / 2)))
        boxes.append((left * scale, (H - top - h) * scale, w * scale, h * scale))
        frame = next(stream, None)
        if frame is None:
            break
        box = (round(ax + dx), round(ay + dy), aw, ah)
        u, v = track(prev, frame, [(0, 0)], box, "point")[0]
        dx += float(u)
        dy += float(v)
        if not (0 <= ax + dx <= W - aw and 0 <= ay + dy <= H - ah):
            raise ValueError("Lost anchor. Reacquire before continuing.")
        prev = frame
    return CropPlan((W * scale, H * scale), size, tuple(boxes))


def native_crop(comp, plan, start=0):
    """Build a disconnected crop, resize, Magic Mask and inverse branch on a fresh comp."""
    if current().choose("magic_mask") != "magic_mask":
        raise ValueError("Studio Magic Mask required")
    if any(
        comp.FindTool(name)
        for name in (
            "FollowSubject",
            "MaskCanvas",
            "SubjectMask",
            "ReturnSize",
            "RestoreFrame",
        )
    ):
        raise ValueError("Use a fresh branch")

    def add(kind, name, src, pos):
        comp.SetActiveTool(None)
        node = comp.AddTool(kind, pos, 2)
        if not node or not node.ConnectInput("Input", src.Output):
            raise RuntimeError("Cannot connect " + name)
        node.SetAttrs({"TOOLS_Name": name})
        if node.Name != name:
            raise RuntimeError("Name collision on " + name)
        return node

    def dimensions(node, size):
        for key, value in zip(
            ("XSize", "YSize") if node.ID == "Crop" else ("Width", "Height"), size
        ):
            if not node.SetInput(key, value):
                raise RuntimeError("Missing " + key)

    crop = add("Crop", "FollowSubject", comp.MediaIn1, 1)
    dimensions(crop, plan.boxes[0][2:])
    for axis, key in enumerate(("XOffset", "YOffset")):
        setattr(crop, key, comp.BezierSpline())
        for i, box in enumerate(plan.boxes):
            crop.SetInput(key, box[axis], start + i)
    up = add("BetterResize", "MaskCanvas", crop, 2)
    up.SetInput("KeepAspect", 0)
    dimensions(up, plan.size)
    mask = add("MagicMask", "SubjectMask", up, 3)
    down = add("BetterResize", "ReturnSize", mask, 4)
    down.SetInput("KeepAspect", 0)
    dimensions(down, plan.boxes[0][2:])
    out = add("Crop", "RestoreFrame", down, 5)
    dimensions(out, plan.frame)
    for key in ("XOffset", "YOffset"):
        getattr(out, key).SetExpression("-FollowSubject." + key)
    check_crop(comp, plan, start)
    return mask, out


def verify(
    read,
    keys,
    cache,
    *,
    source,
    tolerance,
    spill=0.05,
    miss=0.15,
    flicker=0.002,
    parts=None,
    outlines=None,
    cuts=None,
    inspect_islands=False,
    method,
):
    """Read (alpha8, labels8) by index. Cache only verified input revisions.

    source identifies the shared shot. method names the candidate and its global settings. Each key identifies
    per-frame source, tracking, annotation and mask revisions. 128 is unscored. Optional outlines replace centroid drift with
    measured edge error, retaining centroid motion as a diagnostic.
    """
    import numpy as np

    if (
        len(keys) < 3
        or not source
        or not method
        or not all(keys)
        or not 0 < tolerance
        or not all(0 <= x < 1 for x in (spill, miss, flicker))
    ):
        raise ValueError("Invalid evidence or limits")
    import hashlib

    matte = hashlib.sha256()
    annotations = []
    reference = hashlib.sha256()
    reference.update(str(source).encode())
    if outlines is not None and len(outlines) != len(keys):
        raise ValueError("Supply independent outline checks on every frame")
    if cuts is not None:
        if outlines is not None or len(cuts) != len(keys):
            raise ValueError("Use one complete contour reference")
        inspect_islands = True
    parts = parts or {}
    if any(type(i) is not int or not 0 <= i < len(keys) for i in parts):
        raise ValueError("Part label outside shot")
    rows = []
    older = prior = None
    shape = None
    for i in range(len(keys)):
        signature = (source, method, i, tuple(keys[max(0, i - 1) : i + 2]))
        if signature not in cache:
            alpha, labels = read(i)
            if (
                alpha.ndim != 2
                or alpha.shape != labels.shape
                or alpha.dtype != np.uint8
                or not np.isin(labels, [0, 128, 255]).all()
            ):
                raise ValueError("Expected matched alpha8 and independent labels")
            fg, bg = labels == 255, labels == 0
            if min(fg.sum(), bg.sum()) < 16:
                raise ValueError("Insufficient independent labels")
            active = alpha >= 128

            def center(a):
                return np.mean(np.nonzero(a), axis=1)

            delta = center(active) - center(fg) if active.any() else None
            cache[signature] = (
                np.packbits(active),
                active.shape,
                delta,
                float(active[bg].mean()),
                float((~active[fg]).mean()),
                hashlib.sha256(labels.tobytes()).digest(),
                np.packbits(fg),
                hashlib.sha256(alpha.tobytes()).digest(),
            )
        bits, dims, delta, leak, lost, digest, seeds, alpha_digest = cache[signature]
        matte.update(str(dims).encode())
        matte.update(alpha_digest)
        annotations.append(digest.hex())
        reference.update(str(dims).encode())
        reference.update(digest)
        if shape and dims != shape:
            raise ValueError("Canvas changed")
        shape = dims
        if i == 0:
            origin = delta
        drift = (
            None
            if delta is None or origin is None
            else float(np.linalg.norm(delta - origin))
        )
        rows.append({"frame": i, "drift": drift, "spill": leak, "miss": lost})
        if i in parts or outlines is not None or inspect_islands:
            coverage = np.unpackbits(bits, count=int(np.prod(shape))).reshape(shape)
        if inspect_islands:
            # Detached pieces can belong to an occluded subject. Flag for review only.
            import cv2

            _, ids, stats, _ = cv2.connectedComponentsWithStats(
                coverage, connectivity=8
            )
            areas = stats[:, cv2.CC_STAT_AREA].copy()
            areas[0] = 0
            if cuts is not None:
                reference.update(repr(("visible", i, cuts[i])).encode())
                rows[-1]["centroid"] = drift
                rows[-1]["drift"], rows[-1]["residuals"] = _visible_error(
                    coverage, cuts[i]
                )
                seeds = (
                    np.unpackbits(seeds, count=coverage.size)
                    .reshape(shape)
                    .astype(bool)
                )
                supported = np.unique(ids[seeds])
                rows[-1]["supported_pixels"] = int(
                    areas[supported].sum() - areas[supported].max(initial=0)
                )
                areas[supported] = 0
            else:
                areas[areas.argmax()] = 0
            rows[-1]["detached_pixels"] = int(areas.sum())
        if outlines is not None:
            reference.update(repr((i, outlines[i])).encode())
            rows[-1]["centroid"] = drift
            rows[-1]["drift"], rows[-1]["residuals"] = _outline_error(
                coverage, outlines[i]
            )
        if i in parts:
            for name, box in sorted(parts[i].items()):
                x, y, w, h = box
                if (
                    min(x, y) < 0
                    or min(w, h) < 1
                    or x + w > shape[1]
                    or y + h > shape[0]
                ):
                    raise ValueError("Part outside canvas")
                reference.update(repr((i, name, box)).encode())
                rows[-1]["miss." + name] = float(
                    1 - coverage[y : y + h, x : x + w].mean()
                )
        if i >= 2:
            # Count isolated changes between agreeing neighbours, including edge chatter.
            solo = (older ^ prior) & (bits ^ prior)
            gain = np.unpackbits(solo & prior).sum()
            rows[-2].update(
                gain=float(gain / np.prod(shape)),
                loss=float((np.unpackbits(solo).sum() - gain) / np.prod(shape)),
            )
        older, prior = prior, bits
    limits = {
        "drift": tolerance,
        "spill": spill,
        "miss": miss,
        "gain": flicker,
        "loss": flicker,
    }
    for group in parts.values():
        limits.update({"miss." + name: miss for name in group})
    first = {}
    for row in rows:
        for k, v in limits.items():
            if row.get(k, 0) is None or row.get(k, 0) > v:
                first.setdefault(k, row["frame"])
    return {
        "source": source,
        "matte": matte.hexdigest(),
        "annotations": annotations,
        "reference": reference.hexdigest(),
        "frames": rows,
        "first": first,
        "reasons": list(first),
        "limits": limits,
    }


def select(apply, probe, restore):
    """Try prepared native candidates under the caller's guard, restoring on failure."""
    reports = {}
    name = "Power Window"
    reference = None
    try:
        while name not in reports:
            if name == "Manual rotoscoping":
                break
            apply(name)
            report = probe()
            evidence = (report["reference"], report["limits"], len(report["frames"]))
            if (
                not evidence[0]
                or not evidence[2]
                or (reference and evidence != reference)
            ):
                raise ValueError("Require matched source, labels, limits and duration")
            reference = evidence
            reports[name] = report
            if not report["reasons"]:
                return {"selected": name, "reports": reports}
            if name == "Fusion Polygon":
                break
            name = route(*(r["reasons"] for r in reports.values()))
        raise RuntimeError("Isolation failed. Re-anchor or repair the matte.")
    except BaseException:
        restore()
        raise


def check_crop(comp, plan, start=0, *, protected=False):
    """Check again after seeding or pasting tools, which can rewire the active node."""
    if protected:
        from matte_quality import check_guard

        check_guard(comp, start, start + len(plan.boxes) - 1)
    upstream = "MediaIn1"
    for name in (
        "FollowSubject",
        "MaskCanvas",
        "SubjectMask",
        "ReturnSize",
        "RestoreFrame",
    ):
        if protected and name == "ReturnSize":
            upstream = "ProtectedContour"
        node = comp.FindTool(name)
        connection = node and node.Input.GetConnectedOutput()
        if not connection or connection.GetTool().Name != upstream:
            raise RuntimeError("Unexpected input to " + name)
        upstream = name
    for node, expected in [
        (comp.FollowSubject, plan.boxes[0][2:]),
        (comp.MaskCanvas, plan.size),
        (comp.ReturnSize, plan.boxes[0][2:]),
        (comp.RestoreFrame, plan.frame),
    ]:
        keys = ("XSize", "YSize") if node.ID == "Crop" else ("Width", "Height")
        if tuple(node.GetInput(k) for k in keys) != tuple(expected):
            raise RuntimeError("Unexpected canvas " + node.Name)
    for i, box in enumerate(plan.boxes):
        for key, value in zip(("XOffset", "YOffset"), box[:2]):
            if (
                comp.FollowSubject.GetInput(key, start + i) != value
                or comp.RestoreFrame.GetInput(key, start + i) != -value
            ):
                raise RuntimeError(f"Crop mismatch at {start + i}")


def _outline_error(mask, outline):
    """Maximum absolute error and signed residuals at two horizontal cuts and one vertical crown probe."""
    import numpy as np

    h, w = mask.shape
    if any(type(v) is not int for row in outline for v in row):
        raise ValueError("Use integer pixel coordinates")
    first, second, (x, top) = outline
    if not 1 <= x < w - 1 or not 0 <= top < h or first[0] == second[0]:
        raise ValueError("Invalid outline probes")
    residuals = []
    for y, left, right in (first, second):
        if not 1 <= y < h - 1 or not 0 <= left < right <= w:
            raise ValueError("Invalid outline width")
        hit = np.flatnonzero(mask[y - 1 : y + 2].sum(axis=0) >= 2)
        if not len(hit):
            return None, []
        residuals.extend((int(hit[0]) - left, int(hit[-1]) + 1 - right))
    hit = np.flatnonzero(mask[:, x - 1 : x + 2].sum(axis=1) >= 2)
    if not len(hit):
        return None, []
    residuals.append(int(hit[0]) - top)
    return max(map(abs, residuals)), residuals


def track_part(frames, name, anchors):
    """Track a named source patch independently. None suspends until a visible re-anchor."""
    if (
        not name
        or 0 not in anchors
        or any(i not in range(len(frames)) for i in anchors)
    ):
        raise ValueError("Expected named part and in-shot anchors")
    path = {}
    for i, frame in enumerate(frames):
        if i in anchors:
            box = anchors[i]
        elif box is not None:
            x, y, w, h = box
            u, v = track(frames[i - 1], frame, [(x + w / 2, y + h / 2)], box, "point")[
                0
            ]
            box = (round(float(u) - w / 2), round(float(v) - h / 2), w, h)
        if box is not None:
            x, y, w, h = box
            if (
                min(x, y) < 0
                or min(w, h) < 5
                or x + w > frame.shape[1]
                or y + h > frame.shape[0]
            ):
                raise ValueError("Part left frame. Split or re-anchor.")
            path[i] = {name: box}
    return path


def _scan(plane, axis, line):
    if axis not in ("x", "y") or plane.ndim != 2:
        raise ValueError("Expected x or y scan on a single plane")
    plane = plane if axis == "x" else plane.T
    if not 1 <= line < len(plane) - 1:
        raise ValueError("Scan outside frame")
    return plane[line - 1 : line + 2]


def source_edge(gray, axis, line, seed, radius, contrast):
    """Refine a visible source landmark by strongest local signed contrast. Never search alpha."""
    import numpy as np

    band = _scan(gray, axis, line)
    if (
        gray.dtype != np.uint8
        or not 0 < abs(contrast) <= 255
        or not 1 <= radius
        or not 0 <= seed < band.shape[1]
    ):
        raise ValueError("Invalid source search")
    lo = max(1, seed - radius)
    hi = min(band.shape[1] - 1, seed + radius)
    gradient = np.diff(np.median(band[:, lo - 1 : hi + 1], axis=0)) * np.sign(contrast)
    if not gradient.size or gradient.max() < abs(contrast):
        raise ValueError("Weak source edge. Re-anchor.")
    return lo + int(gradient.argmax())


def _visible_error(mask, cuts):
    """Measure bounded visible spans only. A hidden endpoint is None."""
    import numpy as np

    errors = []
    lines = set()
    for axis, line, start, stop, left, right in cuts:
        band = _scan(mask, axis, line)
        if (
            not 0 <= start < stop <= band.shape[1]
            or left is right is None
            or (left is not None and right is not None and left >= right)
        ):
            raise ValueError("Invalid visible interval")
        hits = np.flatnonzero(band[:, start:stop].sum(axis=0) >= 2) + start
        lines.add((axis, line))
        for k, expected in ((0, left), (-1, right)):
            if expected is None:
                continue
            if type(expected) != int or not start <= expected <= stop:
                raise ValueError("Invalid visible landmark")
            errors.append(int(hits[k]) - k - expected if hits.size else None)
    if len(lines) < 2 or len(errors) < 3:
        raise ValueError("Insufficient visible landmarks")
    return (None if None in errors else max(map(abs, errors))), errors
