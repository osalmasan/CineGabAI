"""Local proof measurements. All candidates require inspection at source resolution."""

import hashlib
from bisect import bisect_right
from collections import deque
from fractions import Fraction
from functools import partial
from itertools import zip_longest

import av
import grade_acceptance as ga
import numpy as np

import grade_evidence
import skin_review
from visual_editor import rectangles as detect_rectangles

rectangles = partial(detect_rectangles, bodies=True)


def cells(frame, grid):
    h, w = frame.shape
    return frame.reshape(grid, h // grid, grid, w // grid).transpose(0, 2, 1, 3)


def region(grid, index):
    return [grid, int(index) // grid, int(index) % grid]


def shortlist(rows, count=8):
    result = []
    for row in sorted(rows, key=lambda x: -x["score"]):
        if all(
            row["end"] <= prev["start"] or row["start"] >= prev["end"]
            for prev in result
        ):
            result.append(row)
            if len(result) == count:
                break
    return result


class Temporal:
    """Every adjacent pair, plus returns to the previous image after 1–3 frames."""

    def __init__(self):
        self.recent = deque(maxlen=4)
        self.means = []
        self.changes = []
        self.returns = []

    def add(self, gray):
        x = gray.astype(np.float32) * (100 / 255)
        i = len(self.means)
        self.means.append(
            np.concatenate([cells(x, g).mean((2, 3)).ravel() for g in (2, 3, 4)])
        )
        if self.recent:
            delta = cells(abs(x - self.recent[-1]), 4).mean((2, 3)).ravel()
            j = int(delta.argmax())
            self.changes.append(
                {
                    "start": i,
                    "end": i + 1,
                    "cell": region(4, j),
                    "score": round(float(delta[j]), 2),
                }
            )
            if delta.max() >= 8:
                for length in range(1, len(self.recent)):
                    before = self.recent[-length - 1]
                    first = self.recent[-length]
                    onset = cells(abs(first - before), 4).mean((2, 3)).ravel()
                    residual = cells(abs(x - before), 4).mean((2, 3)).ravel()
                    score = np.minimum(onset, delta) - residual
                    j = int(score.argmax())
                    if score[j] >= 8:
                        self.returns.append(
                            {
                                "start": i - length,
                                "end": i,
                                "cell": region(4, j),
                                "score": round(float(score[j]), 2),
                            }
                        )
        self.recent.append(x)

    def report(self, fps):
        width = max(6, round(float(fps)))
        spans = []
        if len(self.means) >= width:
            second = np.abs(np.diff(np.array(self.means), n=2, axis=0))
            for start in range(len(self.means) - width + 1):
                score = np.median(second[start : start + width - 2], axis=0)
                for g, a, b in ((2, 0, 4), (3, 4, 13), (4, 13, 29)):
                    ix = int(score[a:b].argmax()) + a
                    local = float(score[ix] - np.median(score[a:b]))
                    if local >= 1.5:
                        spans.append(
                            {
                                "start": start,
                                "end": start + width,
                                "cell": region(g, ix - a),
                                "score": round(local, 2),
                                "variation": round(float(score[ix]), 2),
                            }
                        )
        return {
            "pairs": len(self.changes),
            "instability": shortlist(spans),
            "brief_changes": shortlist(self.returns),
            "largest_steps": shortlist(self.changes),
        }


def face(rgb, box, index):
    """Box from a detector, never an identity. Sample two inner cheek regions."""
    h, w = rgb.shape[:2]
    try:
        box = np.asarray(box, dtype=float)
    except (TypeError, ValueError):
        return None
    if (
        box.shape != (4,)
        or not np.isfinite(box).all()
        or box.min() < 0
        or box.max() > 1
    ):
        return None
    x, y, r, b = np.rint(box * [w, h, w, h]).astype(int).tolist()
    if min(r - x, b - y) < 32:
        return None
    crop = rgb[y:b, x:r].astype(np.float32)
    gray = crop @ np.array([0.299, 0.587, 0.114], np.float32)
    noise = np.median(np.abs(np.diff(np.diff(gray, axis=0), axis=1))) / 1.349
    edge = np.percentile(np.abs(np.diff(gray, axis=1)), 95)
    skin, limit = skin_review.cheeks(crop)
    light = skin_review.lighting(rgb, [x, y, r, b])
    return {
        "frame": index,
        "box": [x, y, r, b],
        "noise": round(float(noise), 2),
        "edge": round(float(edge), 2),
        "skin": skin,
        "skin_limit": limit,
        "light": light,
    }


def compare_faces(rows, cuts):
    """Compare across distinct shot candidates in a similar brightness range."""
    flags = {
        "lower_chroma": skin_review.controls(rows, cuts),
        "high_noise": [],
        "low_detail": [],
    }

    def take(kind, row, value, ref):
        flags[kind].append(
            {
                "frame": row["frame"],
                "box": row["box"],
                "value": value,
                "reference_frame": ref["frame"],
                "reference_box": ref["box"],
            }
        )

    rows = [row for row in rows if row.get("screen") == "person"]
    for row in rows:
        shot = bisect_right(cuts, row["frame"])
        peers = {}
        for other in rows:
            group = bisect_right(cuts, other["frame"])
            if group != shot:
                peers.setdefault(group, []).append(other)
        for key, kind in (
            ("noise", "high_noise"),
            ("edge", "low_detail"),
        ):

            def value(item, field=key):
                return item[field]

            refs = []
            for group_rows in peers.values():
                size = row["box"][2] - row["box"][0]
                candidates = [
                    p
                    for p in group_rows
                    if 0.5 * size <= p["box"][2] - p["box"][0] <= 2 * size
                ]
                if candidates:
                    refs.append(sorted(candidates, key=value)[len(candidates) // 2])
            if len(refs) < 3:
                continue
            ref = sorted(refs, key=value)[len(refs) // 2]
            v, m = value(row), value(ref)
            if (key == "noise" and v > max(3, 1.6 * m)) or (
                key == "edge" and v < 0.6 * m
            ):
                take(kind, row, v, ref)
    return flags


class FrameColor:
    """Screen whole-image color independently of faces or model observations."""

    def __init__(self):
        self.samples = []

    def add(self, rgb):
        self.samples.append(self.sample(rgb))

    @staticmethod
    def sample(rgb):
        pixels = rgb.astype(np.float32)
        light = pixels @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        usable = pixels[(light > 15) & (light < 240)]
        if len(usable) < light.size / 5 or light.std() < 6:
            return None
        # Upper tail preserves small colored areas in otherwise muted shots.
        chroma = float(np.percentile(np.ptp(usable, axis=1), 95))
        r, g, b = usable.mean(axis=0)
        grid = cells(light, 4).mean(axis=(2, 3))
        return chroma, float(r - g), float(b - g), grid

    def report(self, fps, cuts):
        rows = self.samples
        n = len(rows)
        hold = max(2, round(fps / 4))
        flags = []

        def flag(kind, start, end, ref):
            flags.append({
                "kind": kind, "start": start, "end": end, "reference": ref,
                "chroma": round(rows[start][0], 2),
                "reference_chroma": round(rows[ref][0], 2),
                "cast_rg_bg": [round(v, 2) for v in rows[start][1:3]],
                "reference_cast_rg_bg": [round(v, 2) for v in rows[ref][1:3]],
            })

        # Whole-shot loss can begin or end at a cut, including the first/last shot.
        start = None
        for i in range(n + 1):
            if i < n and rows[i] is not None and rows[i][0] <= 3:
                if start is None:
                    start = i
                continue
            if start is None:
                continue
            if i - start >= hold:
                for a in (start - hold, i):
                    if 0 <= a <= n - hold and all(
                        r is not None and r[0] >= 12 for r in rows[a:a + hold]
                    ):
                        flag("near_monochrome", start, i, a + hold // 2)
                        break
            start = None

        # Smaller changes need stable framing and sustained evidence on both sides.
        for lo, hi in zip([0, *cuts], [*cuts, n]):
            for i in range(lo + hold, hi - hold + 1):
                prev, cur = rows[i - 1], rows[i]
                if prev is None or cur is None or min(prev[0], cur[0]) <= 3:
                    continue
                if abs(prev[0] - cur[0]) >= max(15, 0.6 * max(prev[0], cur[0])):
                    kind = "chroma_step"
                elif max(abs(prev[k] - cur[k]) for k in (1, 2)) >= 20:
                    kind = "cast_step"
                else:
                    continue
                if np.abs(prev[3] - cur[3]).mean() > 10:
                    continue
                if all(
                    r is not None and max(abs(r[k] - base[k]) for k in range(3)) <= 6
                    for base, span in ((prev, rows[i-hold:i]), (cur, rows[i:i+hold]))
                    for r in span
                ):
                    flag(kind, i, i + hold, i - 1)
        return {
            "frames": n, "excluded": rows.count(None),
            "candidates": sorted(flags, key=lambda f: f["start"]),
            "limits": "Reduced RGB, 95th percentile channel spread and mean R-G/B-G. "
            "End exclusive. Steps show the verification window. Verify intent and lighting.",
        }


def source_report(pairs, fps, cuts=(), face_checks=None, *, lighting=None):
    """Measure only sustained differences between structurally similar pictures."""
    hold = max(2, round(fps / 4))
    result = dict(frames=0, compared=0, excluded=0, mismatched=0, candidates=[])
    trace = []
    biases = []
    active = None
    for i, (source, render) in enumerate(pairs):
        if i in cuts:
            active = None
        intent = (lighting or {}).get(str(bisect_right(cuts,i)))
        biases.append(ga.bias(render, source=source, intent=intent))
        trace.append(None)
        result["frames"] += 1
        a, b = FrameColor.sample(source), FrameColor.sample(render)
        if a is None or b is None:
            result["excluded"] += 1
            active = None
            continue
        # A conform supplies correspondence. Reject large layout differences even
        # when duration and timestamps agree. Allow a small global exposure shift.
        delta = source.mean(axis=2) - render.mean(axis=2)
        if abs(delta.mean()) > 32 or delta.std() > 12:
            result["mismatched"] += 1
            active = None
            continue
        result["compared"] += 1
        trace[i] = grade_evidence.regional_difference(source, render)
        if a[0] >= 12 and b[0] <= 3:
            kind = "color_loss"
        elif abs(a[0] - b[0]) >= max(12, 0.45 * max(a[0], b[0])):
            kind = "reduced_chroma" if a[0] > b[0] else "increased_chroma"
        elif max(abs(a[k] - b[k]) for k in (1, 2)) >= 16:
            kind = "cast_shift"
        else:
            active = None
            continue
        if active is None or active["kind"] != kind:
            active = dict(
                kind=kind, start=i, source_chroma=round(a[0], 2),
                render_chroma=round(b[0], 2),
                source_cast_rg_bg=[round(x, 2) for x in a[1:3]],
                render_cast_rg_bg=[round(x, 2) for x in b[1:3]],
            )
        active["end"] = i + 1
        if active["end"] - active["start"] == hold:
            result["candidates"].append(active)
    result["shadow_review"] = ga.sustained(biases, cuts, hold)
    result["changes"] = grade_evidence.changes(trace, fps, cuts)
    result["cheeks"] = []
    result["unverified_regions"] = []
    for row in face_checks or ():
        if not row.get("cheeks_visible", True) and not row.get("source_assisted"):
            if trace[row["frame"]] is not None and row["kind"] == "local_chroma_loss":
                result["unverified_regions"].append(dict(
                    frame=row["frame"], box=row["box"], kind="region_chroma_loss"
                ))
            continue
        if trace[row["frame"]] is None:
            row = dict(frame=row["frame"], box=row["box"], kind="unavailable",
                       reason="unusable source pair")
        result["cheeks"].append(row)
    result["limits"] = (
        "End exclusive. First-frame RGB proxies. Check alignment, input transform, "
        "lighting and intended grade. A difference alone does not establish a defect."
    )
    return result


def compare_source(report, path, faces=(), *, model=None, lock=None):
    """Compare a local source conform at proof cadence without leaking its path."""
    def fingerprint():
        with open(path, "rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    fps = Fraction(report["fps"])
    cuts = ga.boundaries(report, lock)
    sha = fingerprint()
    boxes = {}
    for row in faces:
        if row.get("screen") != "person":
            continue
        x, y, right, bottom = row["box"]
        visible = row.get("cheeks_visible", True)
        if visible or min(right - x, bottom - y) >= 48:
            boxes.setdefault(row["frame"], []).append((row["box"], visible))
    checks = []
    candidates, crops = [], []

    def pairs():
        with av.open(str(path)) as src, av.open(report["file"]) as proof:
            if len(src.streams.video) != 1:
                raise ValueError("Expected one source video stream")
            stream = src.streams.video[0]
            if stream.average_rate != fps:
                raise ValueError("Color source frame rate mismatch")
            streams = zip_longest(src.decode(video=0), proof.decode(video=0))
            for i, pair in enumerate(streams):
                for frame in pair:
                    if frame is None:
                        raise ValueError("Color source length mismatch")
                    if frame.pts is None or abs(
                        frame.pts * frame.time_base * fps - i
                    ) > Fraction(1, 10):
                        raise ValueError("Color source timestamp mismatch")
                if i in boxes:
                    width, height = pair[1].width, pair[1].height
                    images = [
                        frame.reformat(width=width, height=height, format="rgb24").to_ndarray()
                        for frame in pair
                    ]
                    for box, visible in boxes[i]:
                        row = dict(frame=i, box=box, cheeks_visible=visible,
                                   **grade_evidence.cheeks(*images, box))
                        if visible:
                            row["secondary"] = ga.secondary(*images, box)
                        checks.append(row)
                        if model and not visible and row["kind"] == "local_chroma_loss":
                            x, y, right, bottom = box
                            if skin_review.source_match(*(im[y:bottom, x:right] for im in images)):
                                candidates.append(row)
                                crops.append(skin_review.context(images[0], box))
                                if len(candidates) == 48:
                                    skin_review.check_sources(candidates, crops, model)
                                    candidates.clear()
                                    crops.clear()
                    del images
                yield tuple(
                    f.reformat(width=160, height=96, format="rgb24").to_ndarray()
                    for f in pair
                )

        if candidates:
            skin_review.check_sources(candidates, crops, model)

    result = source_report(pairs(), fps, cuts, checks, lighting=(lock or {}).get("lighting_bias"))
    if result["frames"] != report["frames"] or sha != fingerprint():
        raise ValueError("Source or proof changed during color comparison")
    return dict(result, sha256=sha, proof_hash=report.get("sha256"), boundaries=cuts,
                boundary_source="locked" if lock is not None else "detected",
                disputed_cuts=sorted(set(report.get("cuts", ())) ^ set(cuts)))


def measure(report, model="qwen", *, samples=()):
    fps = Fraction(report["fps"])
    cuts = report["cuts"]
    n = report["frames"]
    sample = set(range(0, n, max(1, round(fps / 2))))
    for start, end in zip([0, *cuts], [*cuts, n]):
        sample.add((start + end - 1) // 2)
    sample.update(samples)
    bodies, small, hands = {}, [], []
    temporal = Temporal()
    color = FrameColor()
    batch = []
    rows = []
    failed = []
    crops = []

    def flush():
        thumbs = [
            v.reformat(
                width=640,
                height=max(1, round(v.height * 640 / v.width)),
                format="rgb24",
            ).to_ndarray()
            for i, v in batch
        ]
        for (i, v), result in zip(batch, rectangles(thumbs), strict=True):
            if result is None:
                failed.append(i)
                continue
            bodies[str(i)] = len(result["body"]) if "body" in result else None
            if result.get("hand"):
                hands.append(i)
            if result.get("face"):
                rgb = v.to_ndarray(format="rgb24")
                for box in result["face"]:
                    row = face(rgb, box, i)
                    if row is None:
                        small.append(i)
                    else:
                        rows.append(row)
                        crops.append(skin_review.context(rgb, row["box"]))
        batch.clear()

    with av.open(report["file"]) as video:
        video.streams.video[0].cctx.thread_count = 5
        for index, frame in enumerate(video.decode(video=0)):
            color.add(frame.reformat(width=160, height=96, format="rgb24").to_ndarray())
            temporal.add(
                frame.reformat(width=240, height=144, format="gray").to_ndarray()
            )
            if index in sample:
                batch.append((index, frame))
                if len(batch) >= 16:
                    flush()
        if batch:
            flush()
    if len(temporal.means) != n:
        raise ValueError("Incomplete motion coverage")
    skin_review.screen(rows, crops, model)
    return {
        "temporal": temporal.report(fps),
        "frame_color": color.report(fps, cuts),
        "face_samples": sorted(sample),
        "bodies": bodies,
        "hands": hands,
        "small_faces": small,
        "unavailable": failed,
        "faces": rows,
        "comparisons": compare_faces(rows, cuts),
        "limits": "Screen grids approximate panels. [grid,row,column] starts at zero. Inspect changes and face boxes directly. Noise, edge detail and cheek chroma are proxies. Verify lighting, movement, texture and deliberate effects.",
    }
