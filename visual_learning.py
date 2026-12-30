"""Local example-based visual learning. Times are relative to the decoded excerpt."""

import hashlib
from pathlib import Path

import av
import numpy as np

import reference as ref
import visual_editor as editor
from visual_curves import curves, transfer
from visual_layers import layered_grids
from visual_tracks import action, continuity, track

VERSION = 3


def extent(profile):
    # Strong contiguous support rejects scattered changes outside the active panel.
    profile = np.convolve(profile, [0.25, 0.5, 0.25], mode="same")
    line = profile > profile.max() * 0.29
    segments = np.flatnonzero(np.diff(np.r_[False, line, False])).reshape(-1, 2)
    return max(segments, key=lambda p: p[1] - p[0])


def patches(frames):
    for i in range(1, len(frames)):
        d = np.abs(frames[i].astype("f") - frames[i - 1]).mean(2)
        if d.max() < 22:
            continue
        support = d >= 12
        x, r = extent(support.mean(0))
        y, b = extent(support[:, x:r].mean(1))
        x, r = extent(support[y:b].mean(0))
        w, h = r - x, b - y
        part = d[y:b, x:r]
        if min(w, h) < 5 or part.mean() < 18 or (part >= 10).mean() < 0.50:
            continue
        if part.sum() < 0.35 * d.sum():
            continue
        yield (i, x + w / 2, y + h / 2, w, h, float(part.mean()))


def layout(group, rows, cols, times, width, height):
    points = np.array(group)
    indices = points[:, 0].astype(int)
    if times[indices[-1]] - times[indices[0]] > 2.5:
        return
    center = points[:, 1:3]
    size = np.median(points[:, 3:5], axis=0)
    if np.max(abs(points[:, 3:5] / size - 1)) > 0.37:
        return
    start = center.min(0)
    step = (center.max(0) - start) / np.maximum(1, np.array([cols, rows]) - 1)
    step = np.where(step == 0, size, step)
    if np.max(abs(step / size - 1)) > 0.32:
        return
    coord = (center - start) / step
    cell = np.rint(coord).astype(int)
    if np.max(abs(coord - cell)) > 0.2 or np.any(cell >= [cols, rows]):
        return
    keys = cell[:, 1] * cols + cell[:, 0]
    if len(set(keys)) != rows * cols:
        return
    origin = np.maximum(0, np.rint(start - size / 2)).astype(int)
    wh = np.minimum([width, height] - origin, np.rint(step * [cols, rows]).astype(int))
    if (wh < [width * 0.25, height * 0.25]).any():
        return
    if rows * cols == 3 and (wh < [width * 0.45, height * 0.45]).any():
        return
    ordered = indices[np.argsort(keys)].reshape(rows, cols)
    arrivals = np.broadcast_to(ordered, (3, 3)).ravel()
    return {
        "kind": "grid" if rows * cols == 9 else "columns" if cols == 3 else "rows",
        "box": np.r_[origin, wh].tolist(),
        "start": int(indices[0]),
        "end": int(indices[-1] + 1),
        "cells": (arrivals - indices[0]).tolist(),
        "delays": np.round(times[arrivals] - times[indices[0]], 5).tolist(),
    }


def signature(frame, box):
    x, y, w, h = box
    tile = frame[y : y + h, x : x + w]
    return [
        int(v)
        for row in np.array_split(tile, 3)
        for part in np.array_split(row, 3, axis=1)
        for v in np.rint(part.mean((0, 1)))
    ]


def detect(frames, times):
    times = np.asarray(times)
    n, h, w = frames.shape[:3]
    changes = []
    for patch in patches(frames):
        # Ignore a short exposure tail in the same tile.
        if changes:
            i, x, y, w0, h0, energy = changes[-1]
            j, u, v, _w1, _h1, power = patch
            if (
                times[j] - times[i] < 0.2
                and abs(u - x) < w0 * 0.22
                and abs(v - y) < h0 * 0.22
            ):
                if power > energy:
                    changes[-1] = patch
                continue
        changes.append(patch)
    events = []
    blocked = set()
    for rows, cols in [(3, 3), (1, 3), (3, 1)]:
        count = rows * cols
        candidates = []
        for j in range(len(changes) - count + 1):
            group = changes[j : j + count]
            if any(p[0] in blocked for p in group):
                continue
            event = layout(group, rows, cols, times, w, h)
            if event:
                candidates.append((sum(p[-1] for p in group), event))
        # Adjacent reveals can share a boundary. Favor the strongest complete set.
        for _, event in sorted(candidates, key=lambda item: -item[0]):
            span = range(event["start"], event["end"])
            if blocked.isdisjoint(span):
                events.append(event)
                blocked.update(span)
    for layered in layered_grids(frames, times, events):
        span = range(layered["start"], layered["end"])
        events = [e for e in events if e["start"] not in span]
        events.append(layered)
        blocked.update(span)
    # Check changes on both sides to separate single-frame flashes from cuts.
    motion = np.zeros(n)
    for i in range(1, n):
        motion[i] = abs(frames[i].astype("f") - frames[i - 1]).mean()
    for i in range(1, n - 1):
        if i in blocked or motion[i] < 12:
            continue
        context = motion[max(1, i - 5) : i + 6]
        if motion[i] < max(12, 3 * np.median(context)):
            continue
        distance = abs(frames[i - 1].astype("f") - frames[i + 1]).mean()
        flash = distance < motion[i] * 0.28
        # A collage panel can spike whole-frame energy while other panels stay put.
        delta = abs(frames[i].astype("f") - frames[i - 1]).mean(2)
        regions = [
            part.mean()
            for row in np.array_split(delta, 3)
            for part in np.array_split(row, 3, axis=1)
        ]
        # Allow a static foreground if a broad two-dimensional field changes abruptly.
        coverage = (delta > 8).reshape(3, h // 3, 3, w // 3).mean((1, 3))
        field = (np.array(regions).reshape(3, 3) >= 10) & (coverage > 0.20)
        wide = field.sum() >= 5 and field.any(0).sum() >= 2 and field.any(1).sum() >= 2
        layered = (
            wide
            and motion[i] > 5 * max(1, np.median(context))
            and (delta > 8).mean() > 0.34
        )
        if (
            not flash
            and not layered
            and (motion[i] < 22 or sum(x >= 12 for x in regions) < 7)
        ):
            continue
        if flash:
            blocked.add(i + 1)
        elif motion[i + 1] > 0.6 * motion[i] or motion[i - 1] > 0.6 * motion[i]:
            continue
        events.append(
            {
                "kind": "flash" if flash else "cut",
                "start": i,
                "end": i + 1,
                "box": [0, 0, w, h],
            }
        )
    extra = curves(frames, times)
    events = [
        e for e in events if not any(f["start"] <= e["start"] < f["end"] for f in extra)
    ]
    events.extend(extra)
    for e in events:
        first, last = e["start"], e["end"]
        before = max(0, first - 2)
        after = min(n - 1, last + 1)
        e.update(
            seconds=round(float(times[first]), 5),
            duration=round(
                float(times[last - 1] - times[first] + np.median(np.diff(times))), 5
            ),
            anchors=[signature(frames[i], e["box"]) for i in (before, after)],
            motion=[round(float(motion[i]), 2) for i in (before, after)],
        )
    return sorted(events, key=lambda e: e["start"])


def scan(path):
    frames = []
    times = []
    with path.open("rb") as f, ref.video(f) as c:
        if not c.streams.video:
            raise ValueError("No video track")
        for frame in c.decode(video=0):
            if frame.pts is None:
                raise ValueError("Missing frame timing")
            if not frames:
                first = frame.time
                rotation = frame.rotation
            t = frame.time - first
            if t >= 60.001 or len(frames) >= 1800:
                raise ValueError("Use an excerpt up to 60 seconds and 1800 frames")
            if times and t <= times[-1]:
                raise ValueError("Ambiguous frame timing")
            times.append(t)
            frames.append(
                np.rot90(
                    frame.reformat(width=192, height=108, format="rgb24").to_ndarray(),
                    int(rotation / 90),
                )
            )
    if len(frames) < 4:
        raise ValueError("Need at least four frames")
    a = np.stack(frames)
    return {
        "size": [a.shape[2], a.shape[1]],
        "frames": len(frames),
        "fps": round(float(1 / np.median(np.diff(times))), 4),
        "events": detect(a, times),
    }


def recall(lib, key):
    if (lib / "patterns").is_symlink():
        raise ValueError("Use a private patterns directory")
    data = ref.read(lib / "patterns", key)
    if data["version"] not in (1, 2, VERSION) or data["sha256"][:24] != key:
        raise ValueError("Relearn from the reference")
    return data


def learn(lib, path):
    if (lib / "patterns").is_symlink():
        raise ValueError("Use a private patterns directory")
    if path.suffix.lower() not in ref.FORMATS or not path.is_file():
        raise ValueError("Expected a local video file")
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    key = sha[:24]
    if (lib / "patterns" / (key + ".json")).is_file():
        cached = recall(lib, key)
        if cached["sha256"] != sha:
            raise ValueError("Pattern ID collision")
        if cached["version"] == VERSION:
            return cached
    result = dict(id=key, sha256=sha, schema=ref.SCHEMA, version=VERSION, **scan(path))
    ref.save(lib / "patterns", result)
    return result


def window(path, shot, times):
    # Fit the actual picture into a fixed proof canvas, preserving aspect ratio.
    from PIL import ImageOps

    size = {"wide": (576, 324), "vertical": (324, 576), "square": (432, 432)}[
        shot["shape"]
    ]
    frames = []
    with path.open("rb") as f, ref.video(f) as c:
        for i, frame in enumerate(c.decode(video=0)):
            if not i:
                first = frame.time
            if frame.time - first < times[len(frames)] - 1e-6:
                continue
            rgb = np.asarray(
                ImageOps.pad(frame.to_image().rotate(frame.rotation, expand=True), size)
            )
            while (
                len(frames) < len(times)
                and frame.time - first >= times[len(frames)] - 1e-6
            ):
                frames.append(rgb)
            if len(frames) == len(times):
                return np.stack(frames)
    raise ValueError("Incomplete preview handles")


def encode(path, frames):
    with av.open(str(path), "w") as out:
        stream = out.add_stream("libx264", rate=30)
        stream.cctx.height, stream.cctx.width = frames.shape[1:3]
        stream.cctx.pix_fmt = "yuv420p"
        for rgb in frames:
            out.mux(stream.encode(av.VideoFrame.from_ndarray(rgb, "rgb24")))
        out.mux(stream.encode())


def verify(path, a, b, expected):
    # Recover actual switch times independently from the encoded pixels.
    with path.open("rb") as f, ref.video(f) as c:
        decoded = np.stack(
            [frame.to_ndarray(format="rgb24") for frame in c.decode(video=0)]
        )
        if c.streams.audio or decoded.shape != a.shape:
            raise ValueError("Unexpected proof format")
    n, h, w, _ = a.shape

    def distances(source):
        delta = abs(decoded.astype("f") - source)
        return delta.reshape(n, 3, h // 3, 3, w // 3, 3).mean((2, 4, 5)).reshape(n, 9)

    diff = distances(a) - distances(b)
    ok = []
    for j, t in enumerate(expected):
        # Require a persistent change, allowing one frame of encoding ambiguity.
        ok.append(bool((diff[: t - 1, j] < -5).all() and (diff[t + 1 :, j] > 5).all()))
    return sum(ok)


def proof(folder, paths, pair, event):
    folder = folder.expanduser().resolve()
    if any((p / ".git").exists() for p in folder.parents):
        raise ValueError("Keep previews outside Git")
    spatial = "delays" in event
    delays = event.get("delays", [max(event.get("ticks", [0])) / 2] * 9)
    switches = 7 + np.rint(np.array(delays) * 30).astype(int)
    count = int(switches.max()) + 8
    if not spatial:
        count = 15 + round(max(event.get("ticks", [0])) * 30)
    times = (np.arange(count) - (count - 1) / 2) / 30
    a, b = [
        window(paths[s["id"]], s, times + s["seconds"])
        for s in (pair["out"], pair["in"])
    ]
    _, h, w, _ = a.shape
    starts = switches.reshape(3, 3).repeat(h // 3, 0).repeat(w // 3, 1)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    clean = np.repeat(int(np.median(switches)), 9)
    encode(
        folder / "clean.mp4",
        np.where((np.arange(count) >= clean[0])[:, None, None, None], b, a),
    )
    dest = folder / "learned.mp4"
    if spatial:
        encode(
            dest, np.where((np.arange(count)[:, None, None] >= starts)[..., None], b, a)
        )
        checked = verify(dest, a, b, switches)
    else:
        expected = transfer(a, b, event)
        encode(dest, expected)
        with dest.open("rb") as f, ref.video(f) as c:
            actual = np.stack(
                [frame.to_ndarray(format="rgb24") for frame in c.decode(video=0)]
            )
            if c.streams.audio or actual.shape != expected.shape:
                raise ValueError("Unexpected proof format")
        errors = (
            abs(actual.astype("f") - expected)
            .reshape(count, 3, h // 3, 3, w // 3, 3)
            .mean((2, 4, 5))
        )
        checked = int((errors.max(0) < 12).sum())
    return {
        "directory": str(folder),
        "frames": count,
        "fps": 30,
        "clean_cells": verify(folder / "clean.mp4", a, b, clean),
        "verified_cells": checked,
    }


def compact(event):
    return {
        k: v
        for k, v in event.items()
        if k not in ("anchors", "motion", "curve", "ticks")
    }


KINDS = ("grid", "columns", "rows", "open-x", "open-y", "dip", "dissolve", "cut")


def judge_shots(a, b, transition):
    decision = editor.judge(a, b, transition)
    seen = []
    for kind in ("face", "hand", "motion"):
        if kind == "motion" and seen:
            continue
        source = a["tracks"][kind]
        target = b["tracks"][kind]
        if source:
            seen.append(kind if not target else kind + " pair")
            cost, flags = continuity(source, target)
            decision["penalty"] = round(decision["penalty"] + cost, 2)
            decision["flags"].extend(flags)
            if flags and (transition == "cut" or decision["choice"] != "clean"):
                decision["choice"] = "review"
    decision["tracking"] = seen
    decision["hand_check"] = "sampled" if a["pose"] and b["pose"] else "unavailable"
    return decision


def assess(shortlist, paths, *, all_rows=False):
    def key(shot):
        return shot["id"], shot["seconds"]

    shots = {
        key(pair[k]): pair[k] for _, _, _, pair in shortlist for k in ("out", "in")
    }
    samples = {
        k: window(paths[k[0]], s, np.array([-0.24, -0.12, 0, 0.12, 0.24]) + k[1])
        for k, s in shots.items()
    }
    boxes = editor.rectangles([f for frames in samples.values() for f in frames])
    evidence = {}
    for i, (k, frames) in enumerate(samples.items()):
        batch = boxes[5 * i : 5 * i + 5]
        faces = (
            None if None in batch else [r for sample in batch for r in sample["face"]]
        )
        f = editor.features(frames[1:4], faces)
        f["tracks"] = {
            kind: track([(s or {}).get(kind, []) for s in batch], kind)
            for kind in ("face", "hand")
        }
        f["tracks"]["motion"] = action(frames)
        f["pose"] = all(s and "hand" in s for s in batch)
        evidence[k] = f

    def grade(row):
        rank, item, event, pair = row
        a, b = [evidence[key(pair[k])] for k in ("out", "in")]
        decision = judge_shots(a, b, event["kind"])
        return ((rank[0] + decision["penalty"], *rank), item, event, pair, decision)

    if all_rows:
        return list(map(grade, shortlist)), evidence
    return min(map(grade, shortlist), key=lambda r: r[0])


def apply(lib, items, paths, preview=None, shape=None, kind=None):
    options = [
        (item, e)
        for item in items
        for e in item["events"]
        if e["kind"] in KINDS and (not kind or kind == e["kind"])
    ]
    if not options:
        return {"status": "no pattern"}
    clips = [(p, ref.index(lib, p)) for p in paths]
    groups = {}
    for p, c in clips:
        if not shape or c["shape"] == shape:
            groups.setdefault(c["shape"], []).append((p, c))
    excluded = {item["id"] for item in items}
    shortlist = []
    for item, e in options:
        targets = np.array([[0, 0, m, *a] for m, a in zip(e["motion"], e["anchors"])])
        pairs = [
            pair
            for group in groups.values()
            for pair in ref.rank_pairs(
                targets,
                group,
                excluded,
                0.30 + max(e.get("delays", e.get("ticks", [0]))) / 2,
                6,
                shape,
                False,
            )
        ]
        for pair in pairs:
            if max(pair[k]["cost"] for k in ("out", "in")) > 95:
                continue
            rank = (pair["cost"], item["id"], e["start"])
            shortlist.append((rank, item, e, pair))
    if not shortlist:
        return {"status": "no match"}
    shortlist.sort(key=lambda r: r[0])
    _, item, e, pair, decision = assess(shortlist[:8], {c["id"]: p for p, c in clips})
    result = {
        "editor": decision,
        "status": "candidate",
        "id": item["id"],
        "event": compact(e),
        "pair": pair,
    }
    if preview:
        check = proof(preview, {c["id"]: p for p, c in clips}, pair, e)
        result["proof"] = check
        result["status"] = (
            "timing verified"
            if check["verified_cells"] == check["clean_cells"] == 9
            else "review required"
        )
        if result["status"] == "review required":
            decision["choice"] = "review"
            decision["flags"].append("proof mismatch")
    return result


def handoff(result):
    if "pair" not in result:
        return result
    data = {k: result[k] for k in ("id", "status")}
    data.update({k: result["event"][k] for k in ("kind", "start")})
    data.update({k: result["editor"][k] for k in ("choice", "flags", "face_check")})
    for k in ("tracking", "hand_check"):
        if k in result["editor"]:
            data[k] = result["editor"][k]
    for side in ("out", "in"):
        shot = result["pair"][side]
        data[side] = {k: shot[k] for k in ("name", "seconds")}
    return data


def configure(commands):
    cmd = commands.add_parser("learn", help="Learn and reuse visual transition timing")
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("source", nargs="?")
    source.add_argument("--reuse", metavar="ID_OR_AUTO")
    cmd.add_argument(
        "--sample", action="store_true", help="Authorized silent URL sample only"
    )
    cmd.add_argument("--at", type=float, help="URL sample cue in seconds")
    cmd.add_argument("--clips", nargs="+", type=Path)
    cmd.add_argument(
        "--brief", action="store_true", help="Compact shot handoff with review warnings"
    )
    cmd.add_argument(
        "--story",
        choices=["discovery", "journey", "encounter"],
        help="Build a four-shot associative scene from two reference cuts",
    )
    cmd.add_argument("--notes", type=Path, help="Private shot tags for --story")
    cmd.add_argument(
        "--emotion",
        choices=["wonder", "warmth", "nostalgia"],
        help="Compare story alternatives with an intended feeling",
    )
    cmd.add_argument(
        "--director",
        action="store_true",
        help="Render and critique variable-length story cuts",
    )
    cmd.add_argument(
        "--outline",
        action="store_true",
        help="Compare story directions without rendering",
    )
    cmd.add_argument(
        "--take",
        type=int,
        choices=(1, 2, 3),
        help="Keep one numbered outline direction",
    )
    cmd.add_argument(
        "--story-first",
        action="store_true",
        help="Rank narrative connections before editing",
    )
    cmd.add_argument(
        "--visual-reasoning",
        action="store_true",
        help="Compare local Vision features across moments",
    )
    cmd.add_argument(
        "--temporal",
        action="store_true",
        help="Track action phases and recurring motifs",
    )
    cmd.add_argument(
        "--temporal-feedback", type=Path, help="Local blind preference pairs (JSON)"
    )
    cmd.add_argument(
        "--cinema-profile",
        type=Path,
        help="Approved editing standards for automatic concept selection",
    )
    cmd.add_argument(
        "--location-audio",
        type=Path,
        help="Directory of aligned stereo WAVs for review.mp4",
    )
    modes = cmd.add_mutually_exclusive_group()
    modes.add_argument(
        "--craft-only",
        choices=("grounding", "composition", "progression", "variety"),
        help="Try one director feature by itself",
    )
    modes.add_argument(
        "--craft",
        action="store_true",
        help="Try measured composition and narrative progression with the director",
    )
    cmd.add_argument(
        "--qwen",
        action="store_true",
        help="Use local Qwen3-VL only to label visible subjects, actions and framing",
    )
    cmd.add_argument(
        "--motion-critique",
        action="store_true",
        help="Review every rendered frame and join",
    )
    cmd.add_argument("--seconds", type=float)
    cmd.add_argument("--beats", type=Path)
    cmd.add_argument("--kind", choices=KINDS)
    cmd.add_argument("--shape", choices=["wide", "vertical", "square"])
    cmd.add_argument(
        "--preview", type=Path, help="New private directory for silent comparisons"
    )


def run(args, lib):
    director = getattr(args, "director", False)
    outline = getattr(args, "outline", False)
    take = getattr(args, "take", None)
    construct = getattr(args, "story_first", False)
    semantic = getattr(args, "visual_reasoning", False)
    motion = getattr(args, "motion_critique", False)
    qwen = getattr(args, "qwen", False)
    craft_mode = getattr(args, "craft", False)
    craft_only = getattr(args, "craft_only", None)
    temporal = getattr(args, "temporal", False)
    feedback = getattr(args, "temporal_feedback", None)
    profile = getattr(args, "cinema_profile", None)
    audio = getattr(args, "location_audio", None)
    if (profile or audio) and not director:
        raise ValueError("Cinema and location audio require --director")
    if temporal and not director:
        raise ValueError("--temporal requires --director")
    if feedback and not (temporal or profile):
        raise ValueError("--temporal-feedback requires --temporal")
    if craft_only and not director:
        raise ValueError("--craft-only requires --director")
    if craft_mode and not director:
        raise ValueError("--craft requires --director")
    if qwen and not director:
        raise ValueError("--qwen requires --director")
    if (semantic or motion) and not director:
        raise ValueError("Visual reasoning and motion critique require --director")
    if (outline or construct or take is not None) and not director:
        raise ValueError("--story-first, --outline and --take require --director")
    if director and not args.story:
        raise ValueError("--director needs --story")
    if not director and any(
        getattr(args, k, None) is not None for k in ("seconds", "beats")
    ):
        raise ValueError("--seconds and --beats require --director")
    if args.emotion and not args.story:
        raise ValueError("--emotion needs --story")
    if args.notes and not args.story:
        raise ValueError("--notes needs --story")
    if args.story and (not args.clips or args.kind):
        raise ValueError("--story needs --clips and chooses cuts automatically")
    if args.preview and not args.clips:
        raise ValueError("--preview needs --clips")
    if args.at is not None and not args.sample:
        raise ValueError("--at requires --sample")
    offset = 0
    if args.sample:
        import scout
        from sample_video import capture

        if not args.source:
            raise ValueError("--sample needs a URL")
        _, source, cue = scout.parse(args.source)
        at = args.at if args.at is not None else cue or 0
        if not 0 <= at < 86400:
            raise ValueError("Invalid sample cue")
        path, offset, _ = capture(lib, source, float(at))
        items = [learn(lib, path)]
    elif args.reuse:
        keys = (
            sorted(p.stem for p in (lib / "patterns").glob("*.json"))
            if args.reuse == "auto"
            else [args.reuse]
        )
        items = [recall(lib, key) for key in keys]
    else:
        if "://" in args.source:
            raise ValueError("Use --sample only for authorized links")
        items = [learn(lib, Path(args.source).expanduser())]
    if args.kind and not args.clips:
        items = [
            {**item, "events": [e for e in item["events"] if e["kind"] == args.kind]}
            for item in items
        ]
    if args.story:
        options = {}
        if director:
            import scene_director as planner

            options = {
                "seconds": 6 if args.seconds is None else args.seconds,
                "beats": args.beats,
                "outline": outline,
                "construct": construct,
                "semantic": semantic,
                "motion": motion,
                "qwen": qwen,
                "craft_mode": craft_mode,
                "craft_only": craft_only,
                "temporal": temporal,
                "temporal_feedback": feedback,
                "cinema_profile": profile,
                "location_audio": audio,
                "take": take,
            }
        else:
            import narrative as planner

        result = planner.plan(
            lib,
            items,
            args.clips,
            args.story,
            args.notes,
            args.shape,
            args.preview,
            args.emotion,
            **options,
        )
    elif args.clips:
        result = apply(lib, items, args.clips, args.preview, args.shape, args.kind)
    else:
        result = {
            "patterns": [
                {
                    "id": i["id"],
                    "fps": i["fps"],
                    "size": i["size"],
                    "events": [compact(e) for e in i["events"][:8]],
                    "total": len(i["events"]),
                }
                for i in items[:10]
            ],
            "records": len(items),
        }
    if args.brief:
        result = planner.brief(result) if args.story else handoff(result)
    if args.sample:
        result["sample_offset"] = offset
    return result
