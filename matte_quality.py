"""Conservative corrections and matched native mask review in top-left matte pixels."""

from math import isfinite

from roto import track


def exclusions(frames, anchors, *, radius=5):
    """Follow a confirmed background feature. Loss requires an explicit new anchor."""
    path = []
    point = None
    if radius < 3 or not anchors or any(i < 0 or i >= len(frames) for i in anchors):
        raise ValueError("Invalid exclusion path")
    for i, frame in enumerate(frames):
        if i in anchors:
            point = anchors[i]
        elif point is not None:
            x, y = point
            try:
                point = track(
                    frames[i - 1],
                    frame,
                    [point],
                    (x - radius, y - radius, 2 * radius, 2 * radius),
                    "point",
                )[0]
            except ValueError:
                point = None
        if point is not None:
            x, y = map(round, point)
            h, w = frame.shape
            point = (
                (x, y)
                if radius <= x < w - radius and radius <= y < h - radius
                else None
            )
        path.append(point)
    return path


def inspect(alpha, labels):
    """Labels: 0 confirmed exclusion, 255 protected subject, 128 unscored."""
    import cv2
    import numpy as np

    if (
        alpha.ndim != 2
        or alpha.dtype != np.uint8
        or alpha.shape != labels.shape
        or not np.isin(labels, [0, 128, 255]).all()
    ):
        raise ValueError("Expected matched alpha and labels")
    active = alpha >= 128
    fg, bg = labels == 255, labels == 0
    n, ids = cv2.connectedComponents(active.astype("uint8"))
    inside = np.bincount(ids[fg], minlength=n) > 0
    outside = np.bincount(ids[bg], minlength=n) > 0
    kinds = [
        "protected" if inside[i] else "spill" if outside[i] else "unknown"
        for i in range(1, n)
    ]

    def seeds(region):
        count, groups, stats, _ = cv2.connectedComponentsWithStats(
            region.astype("uint8")
        )
        points = []
        for k in range(1, count):
            x, y, w, h, size = map(int, stats[k])
            if size < 9:
                continue
            patch = np.pad(groups[y : y + h, x : x + w] == k, 1)
            dist = cv2.distanceTransform(patch.astype("uint8"), cv2.DIST_L2, 5)
            if dist.max() < 2:
                continue
            v, u = np.unravel_index(dist.argmax(), dist.shape)
            points.append((x + int(u) - 1, y + int(v) - 1))
        return points

    return {
        "components": kinds,
        "spill": int((active & bg).sum()),
        "lost": int((~active & fg).sum()),
        "negative": seeds(active & bg),
        "positive": seeds(~active & fg),
    }


def stroke_value(anchors, errors, crop):
    """Build a Fusion MagicMaskStrokes value at the reviewed frame, before tracking."""
    x, y, w, h = crop

    def encode(points):
        values = []
        for u, v in points:
            if not x <= u < x + w or not y <= v < y + h:
                raise ValueError("Stroke outside tracked crop")
            values.append(f"{{{(u - x) / w:.8f},{1 - (v - y) / h:.8f}}}")
        return "{" + ",".join(values) + "}"

    if not anchors:
        raise ValueError("Retain a foreground anchor")
    return (
        "MagicMaskStrokes {PosStrokes="
        + encode(list(anchors) + errors["positive"])
        + ",NegStrokes="
        + encode(errors["negative"])
        + "}"
    )


def stabilize(mattes, labels, offsets):
    """Diagnostic only. Repair isolated changes with aligned neighbours and edge guidance."""
    import cv2
    import numpy as np

    a = np.asarray(mattes)
    l = np.asarray(labels)
    if (
        a.ndim != 3
        or a.shape != l.shape
        or a.dtype != np.uint8
        or len(a) < 3
        or len(a) != len(offsets)
        or not np.isin(l, [0, 128, 255]).all()
    ):
        raise ValueError("Need aligned mattes, labels and offsets")
    out = a.copy()
    _, h, w = a.shape
    for i in range(1, len(a) - 1):
        if any(offsets[j] is None for j in (i - 1, i, i + 1)):
            continue

        def align(j, i=i):
            x, y = np.subtract(offsets[i], offsets[j])
            return cv2.warpAffine(
                a[j].astype("float32"),
                np.float32([[1, 0, x], [0, 1, y]]),
                (w, h),
                borderValue=-1024,
            )

        left, right = align(i - 1), align(i + 1)
        stable = (left >= 0) & (right >= 0) & (abs(left - right) < 24)
        target = (left + right) * 0.5
        # Unlabelled opaque features may be fingers, straps or crossing objects.
        soft = (a[i] > 0) & (a[i] < 255) & (abs(a[i] - target) < 48)
        repair = ((l[i] == 0) & (target < 32)) | ((l[i] == 255) & (target > 223))
        use = stable & (repair | (soft & (l[i] == 128)))
        out[i][use] = (
            np.where(repair, target, (target + a[i]) * 0.5)[use].round().astype("uint8")
        )
    return out


def select_native(baseline, candidates, *, minimum=0.70):
    """Rank matched verify reports. Never auto-apply a matte or infer quality from speed."""
    from resolve_edition import current

    limits = baseline["limits"]
    if any(not isfinite(v) or v < 0 for v in limits.values()):
        raise ValueError("Invalid quality limits")
    count = len(baseline["frames"])
    if (
        count < 3
        or not 0 <= minimum <= 1
        or not baseline["reference"]
        or not {"gain", "loss", "drift", "spill", "miss"} <= limits.keys()
    ):
        raise ValueError("Missing baseline")

    def metrics(report):
        if (
            report["reference"] != baseline["reference"]
            or report["limits"] != limits
            or len(report["frames"]) != count
        ):
            raise ValueError("Unmatched evidence")
        worst = 0
        totals = {}
        for i, row in enumerate(report["frames"]):
            if row["frame"] != i:
                raise ValueError("Frame order")
            for key in [*limits, "detached_pixels"]:
                if key in ("gain", "loss") and i in (0, count - 1):
                    continue
                if key.startswith("miss.") and key not in baseline["frames"][i]:
                    continue
                v = row.get(key)
                if v is None or not isfinite(v) or v < 0:
                    return None
                if key in limits:
                    worst = max(worst, v / max(limits[key], 1e-12))
                totals[key] = totals.get(key, 0) + v
        return max(0, 1 - worst), totals

    ref = metrics(baseline)
    if ref is None:
        raise ValueError("Incomplete baseline")
    order = ("standard", "cvt", "adaptive", "polygon")
    rejected = {}
    eligible = []
    for name, report in candidates.items():
        if name not in order:
            raise ValueError("Unknown method")
        feature = "polygon" if name == "polygon" else "magic_mask"
        if current().choose(feature) != feature:
            rejected[name] = ["edition"]
            continue
        result = metrics(report)
        if result is None or report["reasons"] or result[0] < minimum:
            rejected[name] = ["quality"]
            continue
        score, values = result
        worse = [k for k, v in values.items() if v > ref[1][k] + 1e-10]
        if worse or score + 1e-10 < ref[0]:
            rejected[name] = worse or ["confidence"]
            continue
        eligible.append(
            (
                values["spill"],
                values["miss"],
                values["detached_pixels"],
                -score,
                order.index(name),
                name,
            )
        )
    return {"winner": min(eligible)[-1] if eligible else None, "rejected": rejected}


def correction_keys(mattes, labels, anchors, crops):
    """Propose native stroke values on reviewed frames. Omit lost or clean frames."""
    if (
        len(mattes) != len(labels)
        or len(crops) != len(labels)
        or any(i < 0 or i >= len(labels) for i in anchors)
    ):
        raise ValueError("Mismatched correction frames")
    keys = {}
    for i, points in sorted(anchors.items()):
        if not points:
            continue
        errors = inspect(mattes[i], labels[i])
        h, w = mattes[i].shape
        if any(
            not (0 <= x < w and 0 <= y < h) or labels[i][int(y), int(x)] == 0
            for x, y in points
        ):
            raise ValueError("Foreground anchor conflicts with background")
        if errors["positive"] or errors["negative"]:
            keys[i] = stroke_value(points, errors, crops[i])
    return keys


def check_guard(comp, first, last):
    """Reject accidental series wiring after a Fusion paste or reload."""

    def require(socket, name):
        output = socket and socket.GetConnectedOutput()
        if not output or output.GetTool().Name != name:
            raise RuntimeError("Expected connection from " + name)

    for mask in (comp.SubjectMask, comp.ContourGuard):
        require(mask.Input, "MaskCanvas")
        if (
            not mask.Strokes.GetConnectedOutput()
            or mask.GetInput("ProcessedFramesLow") != first
            or mask.GetInput("ProcessedFramesHigh") != last
        ):
            raise RuntimeError("Incomplete parallel solve")
    mix = comp.ProtectedContour
    require(mix.Background, "SubjectMask")
    require(mix.Foreground, "ContourGuard")
    require(mix.EffectMask, "UpperRegion")
    require(comp.ReturnSize.Input, "ProtectedContour")
    if mix.GetInput("Mix") != 1:
        raise RuntimeError("Contour protection disabled")


def bind_guard(comp, first, last, guard):
    """Connect prepared native nodes only on a guarded, reversible Studio trial."""
    from resolve_edition import current

    if current().choose("magic_mask") != "magic_mask":
        raise ValueError("Magic Mask unavailable")
    guard()
    mix = comp.ProtectedContour
    for node, port, output in [
        (comp.SubjectMask, "Input", comp.MaskCanvas.Output),
        (comp.ContourGuard, "Input", comp.MaskCanvas.Output),
        (mix, "Background", comp.SubjectMask.Output),
        (mix, "Foreground", comp.ContourGuard.Output),
        (mix, "EffectMask", comp.UpperRegion.Mask),
        (comp.ReturnSize, "Input", mix.Output),
    ]:
        guard()
        if not node.ConnectInput(port, output):
            raise RuntimeError("Failed to wire " + port)
    guard()
    if not mix.SetInput("Mix", 1):
        raise RuntimeError("Cannot enable contour protection")
    check_guard(comp, first, last)


def exclusion_labels(labels, path, anchors, *, radius):
    """Add vetted background patches until a lost point or foreground crossing."""
    if (
        not anchors
        or len(labels) != len(path)
        or radius < 1
        or any(i < 0 or i >= len(path) for i in anchors)
    ):
        raise ValueError("Invalid exclusion labels")
    result = []
    active = False
    for i, (source, point) in enumerate(zip(labels, path)):
        a = source.copy()
        result.append(a)
        if i in anchors:
            active = True
        if point is None:
            active = False
        if not active:
            continue
        x, y = point
        h, w = a.shape
        if not (radius <= x < w - radius and radius <= y < h - radius):
            active = False
            continue
        region = a[y - radius : y + radius + 1, x - radius : x + radius + 1]
        if (region == 255).any():
            active = False
            continue
        region[:] = 0
    return result


def local_change(reference, raw, trial, region):
    """Check decoded alpha8 against an approved contour and the unfiltered solve.

    Region includes feather and codec margins. Count partial alpha to reject a
    superficially stable result that simply blurs away detail.
    """
    import numpy as np

    if (
        raw.ndim != 3
        or len(raw) < 3
        or any(
            a.shape != raw.shape or a.dtype != np.uint8 for a in (raw, reference, trial)
        )
    ):
        raise ValueError("Matched alpha8 sequences required")
    _, height, width = raw.shape
    x, y, w, h = region
    if any(type(n) is not int for n in region) or not (
        0 <= x < x + w <= width and 0 <= y < y + h <= height
    ):
        raise ValueError("Invalid local protection bounds")
    outside = soft = area = 0
    for base, before, after in zip(reference, raw, trial):
        diff = np.abs(after.astype(np.int16) - before)
        diff[y : y + h, x : x + w] = 0
        outside += int((diff > 8).sum())
        a = base[y : y + h, x : x + w]
        b = after[y : y + h, x : x + w]

        # Bounds apply to each frame, including short occlusions.
        def partial(m):
            return np.count_nonzero((m > 25) & (m < 230))

        soft = max(soft, float(partial(b) / max(1, partial(a))))
        area = max(
            area,
            float(
                np.count_nonzero((b >= 128) ^ (a >= 128))
                / max(1, np.count_nonzero(a >= 128))
            ),
        )
    return {
        "outside": outside,
        "partial_ratio": soft,
        "disagreement": area,
        "safe": not outside and soft <= 1.15 and area <= 0.01,
    }


def contour_policy(
    reference, raw, region, score, trial, *, occluded=None, recheck=None
):
    """Try one bounded editable alternative only if a direct solve regresses.

    score must run independent verification with identical labels, limits and
    unique revisions. trial lazily returns a matching render from a scratch
    composition. The caller owns restoration and any required guard solve.
    """
    from resolve_edition import current

    if current().choose("magic_mask") != "magic_mask":
        return {"route": "polygon"}
    if occluded is not None and len(occluded) != len(raw):
        raise ValueError("Unmatched visibility evidence")
    base = score(reference)

    def evaluate(mattes):
        change = local_change(reference, raw, mattes, region)
        result = select_native(base, {"adaptive": score(mattes)})
        return {**change, **result}

    direct = evaluate(raw)
    if direct["safe"] and direct["winner"]:
        return {"route": "direct", "direct": direct}
    evidence = {"direct": direct}
    if occluded is not None and any(occluded):
        evidence["trigger"] = "occlusion"
    else:
        local = evaluate(trial())
        evidence["local"] = local
        if local["safe"] and local["winner"]:
            return {"route": "local", **evidence}
    return {**evidence, **verify_guard(base, recheck)}


def bind_local(
    comp, canvas, preview, box, blur, low, high, feather, guard, *, verify_only=False
):
    """Mask a prepared native MatteControl after RestoreFrame on a trial copy.

    Box is top-left xywh on the preview. Leave downstream selection to the
    caller until a matched render passes. Recheck with verify_only on reopen.
    """
    from resolve_edition import current

    w, h = preview
    x, y, width, height = box
    if (
        current().choose("magic_mask") != "magic_mask"
        or min(canvas) <= 0
        or canvas[0] * h != canvas[1] * w
        or not 0 <= x < x + width <= w
        or not 0 <= y < y + height <= h
        or not 0 <= low < high <= 1
        or not 0 < blur <= 100
        or not 0 < feather < 1
    ):
        raise ValueError("Invalid contour settings or unavailable edition")
    guard()
    node = comp.LocalContour
    window = comp.ContourWindow
    if any(tool.GetAttrs().get("TOOLB_PassThrough") is True for tool in (node, window)):
        raise RuntimeError("Bypassed contour correction")
    if not verify_only:
        for port, output in [
            ("Background", comp.RestoreFrame.Output),
            ("EffectMask", window.Mask),
        ]:
            guard()
            if not node.ConnectInput(port, output):
                raise RuntimeError("Cannot connect " + port)
    for port, name in [
        (node.Background, "RestoreFrame"),
        (node.EffectMask, "ContourWindow"),
    ]:
        src = port.GetConnectedOutput()
        if not src or src.GetTool().Name != name:
            raise RuntimeError("Expected " + name)
    for tool, settings in [
        (
            window,
            {
                "UseFrameFormatSettings": 0,
                "MaskWidth": canvas[0],
                "MaskHeight": canvas[1],
                "Width": width / w,
                "Height": height / h,
                "Center": {1: (x + width / 2) / w, 2: 1 - (y + height / 2) / h},
                "SoftEdge": feather,
            },
        ),
        (node, {"MatteBlur": blur, "LowMatteThreshold": low, "High": high}),
    ]:
        for key, value in settings.items():
            if not verify_only:
                guard()
                if not tool.SetInput(key, value):
                    raise RuntimeError("Rejected " + key)
            actual = tool.GetInput(key)
            if isinstance(value, dict):
                ok = actual and all(abs(actual[k] - v) < 1e-6 for k, v in value.items())
            else:
                ok = actual is not None and abs(actual - value) < 1e-6
            if not ok:
                raise RuntimeError("Contour readback failed for " + key)
    return node.Output


def verify_guard(primary, recheck):
    """Require independent held-out evidence for the same guard before acceptance."""
    from resolve_edition import current

    if current().choose("magic_mask") != "magic_mask":
        return {"route": "polygon"}
    other = recheck() if recheck else None
    required = ("source", "matte", "annotations", "reference", "frames", "limits")
    for report in (primary, other):
        if (
            not report
            or not all(report.get(k) for k in required)
            or len(report["annotations"]) != len(report["frames"])
        ):
            return {"route": "hold", "reason": "incomplete evidence"}
    if (
        any(primary[k] != other[k] for k in ("source", "matte", "limits"))
        or len(primary["frames"]) != len(other["frames"])
        or primary["reference"] == other["reference"]
        or any(a == b for a, b in zip(primary["annotations"], other["annotations"]))
    ):
        return {"route": "hold", "reason": "unmatched or reused evidence"}
    for report in (primary, other):
        try:
            result = select_native(report, {"adaptive": report})
        except (KeyError, TypeError, ValueError):
            return {"route": "hold", "reason": "incomplete evidence"}
        if not result["winner"]:
            return {"route": "hold", "reason": "guard quality"}
    return {"route": "guard", "verified": True}
