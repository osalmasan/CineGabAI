"""Editable Fusion tracking helpers. Offline operations use OpenCV pixel coordinates."""


from resolve_edition import current
import memory_watchdog


def mask_route(*, complex_edge=False, composite=False):
    if complex_edge is True:
        selected = current().choose('magic_mask')
        return {'magic_mask':'Magic Mask', 'polygon':'Fusion Polygon',
                'manual':'manual rotoscoping'}[selected]
    return "Fusion Polygon" if composite else "Power Window"


def require_complex_edge(complex_edge, composite=False):
    route = mask_route(complex_edge=complex_edge, composite=composite)
    if route != "Magic Mask":
        raise ValueError(f"Use a {route} first. Reserve Magic Mask for complex isolation.")


@memory_watchdog.monitored
def magic(clip, *, seeded, regenerate=False, complex_edge=False):
    """Run on a selected, seeded Color node only. A response is not matte evidence."""
    require_complex_edge(complex_edge)
    if seeded is not True:
        raise ValueError("Select the subject on the reference frame first")
    ok = clip.RegenerateMagicMask() if regenerate else clip.CreateMagicMask("BI")
    if not ok:
        raise RuntimeError("Magic Mask unavailable or failed. Use corrective splines.")
    return ok


def branch(comp, mode, *, complex_edge=False):
    """Connect a tracker for authoring without disturbing the current output."""
    if mode == "person":
        require_complex_edge(complex_edge, composite=True)
    if mode in ('point', 'plane'):
        requested = 'point' if mode == 'point' else 'planar'
        selected = current().choose(requested)
        if selected != requested:
            raise ValueError(f"{requested} unavailable. Rebuild the attachment using {selected}.")
    kind, port = {
        "plane": ("Dimension.PlanarTracker", "Background"),
        "point": ("Tracker", "Input"),
        "person": ("MagicMask", "Input"),
    }[mode]
    tool = comp.AddTool(kind, -1, -1)
    if not tool or not tool.ConnectInput(port, comp.MediaIn1.Output):
        raise RuntimeError(f"Cannot connect {kind}")
    return tool


def track(a, b, points, box, mode):
    """Map vertices between gray frames using reversible feature tracks in xywh."""
    import cv2 as cv
    import numpy as np

    x, y, w, h = box
    if (
        a.ndim != 2
        or a.shape != b.shape
        or min(x, y) < 0
        or min(w, h) < 5
        or y + h > len(a)
        or x + w > a.shape[1]
        or mode not in ("point", "plane")
    ):
        raise ValueError("Invalid track region")
    mask = np.zeros(a.shape, np.uint8)
    mask[y : y + h, x : x + w] = 255
    src = cv.goodFeaturesToTrack(a, 120, 0.015, 4, mask=mask)
    if src is None:
        raise ValueError("No texture")
    dst, ok, err = cv.calcOpticalFlowPyrLK(a, b, src, None)
    back, rev, _ = cv.calcOpticalFlowPyrLK(b, a, dst, None)
    keep = (
        (ok & rev).ravel().astype(bool)
        & (err.ravel() < 24)
        & (np.linalg.norm(back - src, axis=2).ravel() < 1)
    )
    p, q = src[keep, 0], dst[keep, 0]
    if len(p) < (8 if mode == "plane" else 3) or keep.mean() < 0.45:
        raise ValueError("Lost track. Split or re-anchor.")
    v = np.asarray(points, np.float32).reshape(-1, 2)
    if mode == "point":
        delta = np.median(q - p, axis=0)
        if np.median(np.linalg.norm(q - p - delta, axis=1)) > 1.5:
            raise ValueError("Conflicting motion")
        return v + delta
    matrix, valid = cv.findHomography(p, q, cv.RANSAC, 1.5)
    if matrix is None or valid.mean() < 0.7 or valid.sum() < 6:
        raise ValueError("Inconsistent plane")
    corners = np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
    mapped = cv.perspectiveTransform(corners[None], matrix)[0]
    if (
        not cv.isContourConvex(mapped)
        or not 0.5 < cv.contourArea(mapped, oriented=True) / (w * h) < 2
    ):
        raise ValueError("Unstable plane")
    return cv.perspectiveTransform(v[None], matrix)[0]


def refine(mask, *, add=(), remove=(), feather=0):
    """Apply hand corrections in source pixels. Removal takes precedence."""
    import cv2 as cv
    import numpy as np

    if mask.ndim != 2 or mask.dtype != np.uint8 or feather < 0:
        raise ValueError("Expected 8-bit alpha and nonnegative radius")
    out = mask.copy()
    for paths, value in ((add, 255), (remove, 0)):
        for path in paths:
            if len(path) < 3:
                raise ValueError("Incomplete correction")
            cv.fillPoly(out, [np.int32(path)], value)
    return cv.GaussianBlur(out, (0, 0), feather) if feather else out


def contours(mask, tolerance=0.6):
    """Return parent-first (subtract, vertices) paths including internal holes."""
    import cv2 as cv

    paths, hierarchy = cv.findContours(
        (mask >= 128).astype("uint8"), cv.RETR_TREE, cv.CHAIN_APPROX_SIMPLE
    )
    out = []
    for i, path in enumerate(paths):
        depth = 0
        parent = hierarchy[0, i, 3]
        while parent >= 0:
            depth += 1
            parent = hierarchy[0, parent, 3]
        points = cv.approxPolyDP(path, tolerance, True).reshape(-1, 2)
        if len(points) >= 3:
            out.append((bool(depth % 2), points.tolist()))
    if not out:
        raise ValueError("Empty matte")
    return out


def audit(source, plate, reference, rendered, *, tolerance=24, limit=0.005):
    """Compare independent foreground and background interiors, excluding antialiasing."""
    import cv2 as cv
    import numpy as np

    if (
        source.shape != plate.shape
        or rendered.shape != source.shape
        or source.ndim != 3
        or reference.shape != source.shape[:2]
        or any(v.dtype != np.uint8 for v in (source, plate, reference, rendered))
    ):
        raise ValueError("Align 8-bit frames and reference alpha first")

    def diff(a, b):
        return cv.absdiff(a, b).max(axis=2)

    visible = diff(source, plate) > tolerance * 2
    result = {}
    for name, region, expected in (
        ("loss", reference > 240, source),
        ("spill", reference < 15, plate),
    ):
        check = visible & (cv.erode(region.astype(np.uint8), None, iterations=2) > 0)
        if not check.any():
            raise ValueError("Insufficient contrast or missing interior")
        result[name] = float((diff(rendered, expected)[check] > tolerance).mean())
    result["ok"] = max(result.values()) <= limit
    return result


def spline_keys(frames, width, height):
    """Build local, frame-exact Fusion Polyline keys for one continuous region."""
    from math import isfinite

    if width <= 0 or height <= 0 or not frames:
        raise ValueError("Missing geometry")
    keys = {}
    for i, path in enumerate(frames):
        if len(path) < 3 or not all(isfinite(x) and isfinite(y) for x, y in path):
            raise ValueError(f"Invalid contour at {i}")
        pts = {
            j + 1: {
                "__flags": 256,
                "Linear": True,
                "X": x / width - 0.5,
                "Y": 0.5 - y / height,
            }
            for j, (x, y) in enumerate(path)
        }
        keys[i] = {
            1: 0,
            "Flags": {"Linear": True, "LockedY": True},
            "Value": {"__ctor": "Polyline", "Closed": True, "Points": pts},
        }
    return keys


def _span(comp):
    if comp.IsRendering():
        raise RuntimeError("Wait for Fusion to finish before changing or reading paths")
    attrs = comp.GetAttrs()
    lo, hi = attrs["COMPN_RenderStart"], attrs["COMPN_RenderEnd"]
    if lo != 0 or hi < 1 or int(hi) != hi:
        raise ValueError("Expected a zero-based clip with at least two frames")
    return range(int(hi) + 1)


@memory_watchdog.monitored
def start_point(comp, tool, seed, *, append_at=None):
    """Start native Fusion tracking on the active clip. Poll in a later call."""
    caps = current()
    if caps.choose('point') != 'point':
        raise ValueError("Point tracker unavailable. Use corrective polygon keys.")
    if (caps.choose('intellitrack') != 'intellitrack'
            and 'intellitrack' in str(tool.GetInput('Name1', 0)).lower()):
        raise ValueError("Select a standard point tracker before solving.")
    frames = _span(comp)
    x, y = seed
    if not (0 < x < 1 and 0 < y < 1):
        raise ValueError("Choose a visible feature in normalized Fusion coordinates")
    frame = 0 if append_at is None else append_at
    if frame not in frames or frame >= frames[-1]:
        raise ValueError("Invalid tracking start")
    if append_at is not None and frame not in _path_keys(tool):
        raise ValueError("Append from the last verified key")
    comp.CurrentTime = frame
    comp.SetActiveTool(tool)
    if not (
        tool.SetInput("PathCenter", int(append_at is not None))
        and tool.SetInput("PatternCenter1", {1: x, 2: y}, frame)
        and tool.SetInput("TrackForward", 1, frame)
    ):
        raise RuntimeError("Tracker command rejected")


def _path_keys(tool):
    output = tool.TrackedCenter1.GetConnectedOutput()
    if not output:
        return {}
    displacement = output.GetTool().Displacement.GetConnectedOutput()
    return displacement.GetTool().GetKeyFrames() if displacement else {}


def point_path(comp, tool):
    """Reject held defaults and partial paths even when Fusion accepts the command."""
    frames = _span(comp)
    missing = set(frames).difference(_path_keys(tool) or {})
    if missing:
        raise ValueError(f"Incomplete solve at frame {min(missing)}")
    positions = []
    for i in frames:
        value = tool.GetInput("TrackedCenter1", i)
        if not value or not all(0 <= value[k] <= 1 for k in (1, 2)):
            raise ValueError(f"Check attachment at frame {i}")
        positions.append((value[1], value[2]))
    return positions


def check_anchors(path, anchors, width, height, tolerance):
    """Compare independent bottom-left pixel anchors against the normalized solve."""
    from math import hypot, isfinite

    if (
        not path
        or min(width, height) <= 0
        or not isfinite(tolerance)
        or tolerance < 0
        or not {0, len(path) - 1} <= anchors.keys()
    ):
        raise ValueError("Require dimensions, pixel tolerance and both endpoints")
    for i, (x, y) in anchors.items():
        if not 0 <= i < len(path):
            raise ValueError("Anchor outside clip")
        u, v = path[i]
        if not hypot(u * width - x, v * height - y) <= tolerance:
            raise ValueError(f"Drift at frame {i}")


def attached_keys(frames, path, width, height):
    """Convert top-left pixel outlines to local shapes relative to Tracker.Position1."""
    if len(frames) != len(path):
        raise ValueError("Require one tracked position per outline")
    keys = spline_keys(frames, width, height)
    for i, (u, v) in enumerate(path):
        if not (0 <= u <= 1 and 0 <= v <= 1):
            raise ValueError("Invalid track")
        for pt in keys[i]["Value"]["Points"].values():
            pt["X"] += 0.5 - u
            pt["Y"] += 0.5 - v
    return keys


@memory_watchdog.monitored
def start_plane(comp, tool, vertices, width, height):
    """Solve a planar region forward from the first visible frame of a trimmed clip."""
    _span(comp)
    pts = list(vertices)
    shape = spline_keys([pts], width, height)[0]["Value"]
    if any(not (0 <= x < width and 0 <= y < height) for x, y in pts) or not sum(
        x * v - y * u for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1])
    ):
        raise ValueError("Choose a visible nondegenerate planar region")
    comp.CurrentTime = 0
    comp.SetActiveTool(tool)
    if not (
        tool.SetInput("Pattern.Polygon", shape, 0)
        and tool.SetInput("SetReferenceTimeToNow", 1, 0)
        and tool.SetInput("TrackToEnd", 1, 0)
    ):
        raise RuntimeError("Planar tracking command rejected")


def create_transform(comp, tool):
    """Request a transform only after a key for every local frame. Inspect its matrices separately."""
    frames = _span(comp)
    output = tool.Track.GetConnectedOutput()
    if not output or set(frames).difference(output.GetTool().GetKeyFrames() or {}):
        raise ValueError("Incomplete planar solve")
    if not tool.SetInput("CreatePlanarTransform", 1, 0):
        raise RuntimeError("Cannot generate Planar Transform")


@memory_watchdog.monitored
def adaptive_isolation(clip, probe, *, mask_version=None, guard, node=1, repairs=None, window_version=None):
    """On a working copy, probe the live local version and verify any switch.

    guard rechecks claim and clip identity. probe renders the current shot and
    returns tracking_qc.isolation_report with the same reference and settings.
    """
    def check(version, tools):
        guard()
        active = clip.GetCurrentVersion()
        found = set(clip.GetNodeGraph().GetToolsInNode(node) or [])
        if (active['versionType'] != 0 or active['versionName'] != version
                or not tools.issubset(found)
                or ('AI Magic Mask' in found and current().choose('magic_mask') != 'magic_mask')):
            raise RuntimeError("Unexpected local version or native tools")

    guard()
    original = clip.GetCurrentVersion()['versionName']
    window = {'Power Windows', 'Tracking'}
    check(original, window)
    before = probe()
    check(original, window)
    result = dict(selected='Power Window', window=before)
    if not before['reasons']:
        return result
    use_magic = current().choose('magic_mask') == 'magic_mask'
    target = mask_version if use_magic else window_version
    tools = {'AI Magic Mask'} if use_magic else window
    label = 'Magic Mask' if use_magic else 'Corrected Power Window'
    if not target or target == original or target not in (clip.GetVersionNameList(0) or []):
        if not use_magic:
            raise RuntimeError(f"Window failed. Prepare {mask_route(complex_edge=True)} corrections or a corrected tracked window and verify again.")
        raise RuntimeError("Seed a matching local Magic Mask version and retry")
    toggled = False
    try:
        if not clip.LoadVersionByName(target, 0):
            raise RuntimeError(f"Could not select {label}")
        check(target, tools)
        if use_magic and repairs is not None:
            toggled = True
            repairs(True)
            check(target, tools)
        after = probe()
        check(target, tools)
        if (after['reasons'] or after['limits'] != before['limits']
                or after['reference'] != before['reference']
                or after['run'] != before['run'] or len(after['frames']) != len(before['frames'])):
            raise RuntimeError(f"{label} did not pass matched verification")
        return dict(result, selected=label, mask=after)
    except BaseException:
        guard()
        if toggled:
            repairs(False)
            guard()
        active = clip.GetCurrentVersion()
        if active['versionType'] == 0 and active['versionName'] == target:
            if not clip.LoadVersionByName(original, 0):
                raise RuntimeError("Check local version before recovery")
        check(original, window)
        raise
