"""Offline visual reference library. All intervals use decoded, zero-based frames."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import av
import numpy as np

FORMATS = {".mov", ".mp4", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".m2ts"}
SCHEMA = 1


def link(url):
    u = urlsplit(url)
    if u.scheme == "https" and u.netloc in {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.instagram.com",
        "instagram.com",
        "www.tiktok.com",
        "tiktok.com",
        "vm.tiktok.com",
        "vt.tiktok.com",
        "m.tiktok.com",
    }:
        if u.path == "/watch" and u.netloc.endswith("youtube.com"):
            key = parse_qs(u.query).get("v", [""])[0]
            if re.fullmatch(r"[\w-]{11}", key):
                return "https://youtu.be/" + key
        elif re.fullmatch(r"/[a-zA-Z0-9_@./-]+", u.path) and ".." not in u.path:
            return "https://" + u.netloc + u.path
    raise ValueError("Expected a public HTTPS YouTube, Instagram or TikTok link")


def save(lib, data):
    lib.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", dir=lib, delete=False) as tmp:
        json.dump(data, tmp, separators=(",", ":"), allow_nan=False)
    os.replace(tmp.name, lib / (data["id"] + ".json"))


def read(lib, key):
    if not re.fullmatch("[0-9a-f]{24}", key):
        raise ValueError("Use an ID from ref list")
    data = json.loads((lib / (key + ".json")).read_text())
    if data["id"] != key or data["schema"] != SCHEMA:
        raise ValueError("Incompatible record. Re-index the original clip.")
    return data


def transitions(times, delta, colors):
    # Look for sparse changes arriving in all nine cells over successive frames.
    peaks = delta.max(axis=1)
    means = delta.mean(axis=1)
    active = np.flatnonzero(peaks >= 16)
    events = []

    def event(kind, start, end, **details):
        events.append(
            dict(
                kind=kind,
                start=int(start),
                end=int(end),
                seconds=times[start],
                until=times[end],
                **details,
            )
        )

    for group in np.split(active, np.flatnonzero(np.diff(active) > 1) + 1):
        if not 6 <= len(group) <= 24:
            continue
        block = delta[group]
        hits = block >= np.maximum(12, block.max(axis=0) * 0.16)
        if not hits.any(axis=0).all() or hits.sum(axis=1).max() > 5:
            continue
        arrivals = group[hits.argmax(axis=0)]
        if len(set(arrivals)) >= 6:
            tail = int(group[-1] + 1)
            while (
                tail < min(len(peaks), group[-1] + 5)
                and peaks[tail] >= 9
                and means[tail] < 10
            ):
                tail += 1
            event(
                "grid",
                arrivals.min(),
                arrivals.max() + 1,
                order=(np.argsort(arrivals, kind="stable") + 1).tolist(),
                arrivals=arrivals.tolist(),
                settle_end=tail,
                settled_at=times[tail],
            )

    blocked = {i for e in events for i in range(e["start"], e["settle_end"])}
    for i in np.flatnonzero(means >= 17).tolist():
        if i in blocked:
            continue
        if (
            i + 1 < len(means)
            and means[i + 1] >= 17
            and np.abs(colors[i - 1] - colors[i + 1]).mean() < means[i] * 0.32
        ):
            event("flash", i, i + 1)
            blocked.add(i + 1)
            continue
        local = means[max(0, i - 5) : i + 6]
        if means[i] > 2.4 * np.median(local) and (delta[i] > 10).sum() >= 5:
            event("cut", i, i + 1)
    return sorted(events, key=lambda x: x["start"])


def video(handle):
    return av.open(
        handle,
        options={
            "protocol_whitelist": "file",
            "format_whitelist": "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts",
        },
    )


def strip(lib, data, event, path):
    """Export a private filmstrip only on explicit request, with verified source identity."""
    from PIL import Image, ImageDraw, ImageOps

    indices = range(
        max(0, event["start"] - 2),
        min(data["frames"], event.get("settle_end", event["end"]) + 2),
    )
    columns = min(4, len(indices))
    canvas = Image.new(
        "RGB", (columns * 216, ((len(indices) + columns - 1) // columns) * 146)
    )
    draw = ImageDraw.Draw(canvas)
    with path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != data["sha256"]:
            raise ValueError("Filmstrip source differs from indexed reference")
        handle.seek(0)
        with video(handle) as container:
            for i, frame in enumerate(container.decode(video=0)):
                if i in indices:
                    j = i - indices.start
                    x, y = (j % columns) * 216, (j // columns) * 146
                    img = frame.to_image().rotate(data["rotation"], expand=True)
                    canvas.paste(ImageOps.pad(img, (216, 124)), (x, y))
                    draw.text((x + 5, y + 126), str(i))
                if i >= indices.stop - 1:
                    break
    with tempfile.NamedTemporaryFile(
        prefix=data["id"] + "-", suffix=".jpg", dir=lib, delete=False
    ) as f:
        canvas.save(f, "JPEG", quality=92)
    return Path(f.name)


def analyze(handle):
    times, colors, delta = [], [], []
    prev = None
    with video(handle) as container:
        if not container.streams.video:
            raise ValueError("No video track")
        stream = container.streams.video[0]
        stream.cctx.thread_type = "AUTO"
        for frame in container.decode(stream):
            if frame.pts is None:
                raise ValueError("Missing presentation timestamp")
            pts = float(frame.pts * frame.time_base)
            if not times:
                first = pts
                rotation = frame.rotation
                width, height = frame.width, frame.height
                if rotation % 180:
                    width, height = height, width
                shape = (
                    "wide"
                    if width > height
                    else "square"
                    if width == height
                    else "vertical"
                )
            t = round(pts - first, 6)
            if times and times[-1] >= t:
                raise ValueError("Ambiguous frame timing")
            times.append(t)
            rgb = frame.reformat(width=96, height=54, format="rgb24").to_ndarray()
            rgb = np.rot90(rgb, int(rotation / 90)).astype(np.float32)
            h, w, _ = rgb.shape
            cells = rgb.reshape(3, h // 3, 3, w // 3, 3)
            colors.append(cells.mean((1, 3)).ravel())
            delta.append(
                np.abs(cells - prev).mean((1, 3, 4)).ravel()
                if prev is not None
                else np.zeros(9)
            )
            prev = cells
        if len(times) < 2:
            raise ValueError("Need at least two frames")
        times.append(
            round(
                times[-1]
                + (
                    float(frame.duration * frame.time_base)
                    if frame.duration
                    else times[-1] - times[-2]
                ),
                6,
            )
        )

    delta = np.array(delta)
    events = transitions(times, delta, np.array(colors))
    motion = delta.mean(axis=1)
    # Quarter-second search index plus anchors immediately outside each event.
    anchors = {max(0, e["start"] - 2) for e in events}
    anchors.update(
        min(len(colors) - 1, e.get("settle_end", e["end"]) + 1) for e in events
    )
    samples = []
    for i, color in enumerate(colors):
        if i in anchors or not samples or times[i] - samples[-1][1] >= 0.245:
            samples.append(
                [
                    i,
                    times[i],
                    round(float(np.median(motion[max(0, i - 2) : i + 3])), 2),
                    *color.round().astype(int).tolist(),
                ]
            )
    return {
        "frames": len(colors),
        "duration": times[-1],
        "rotation": rotation,
        "shape": shape,
        "events": events,
        "samples": samples,
    }


def index(lib, path):
    if (
        path.suffix.lower() not in FORMATS
        or not path.is_file()
        or path.name.startswith("._")
    ):
        raise ValueError(f"Expected a local video file: {path.name}")
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
        key = digest[:24]
        if (lib / (key + ".json")).is_file():
            data = read(lib, key)
            if data["sha256"] != digest:
                raise ValueError("Library ID collision")
            return data
        handle.seek(0)
        data = dict(
            schema=SCHEMA,
            id=key,
            sha256=digest,
            name=path.name,
            role="candidate",
            **analyze(handle),
        )
    save(lib, data)
    return data


def nearest(data, at):
    if data["role"] == "bookmark":
        raise ValueError(
            "Link only. Add an authorized local file with --source to analyze."
        )
    if not 0 <= at < data["duration"] or not data["events"]:
        raise ValueError("No event or time outside reference")
    event = min(
        data["events"],
        key=lambda e: max(e["seconds"] - at, at - e.get("settled_at", e["until"]), 0),
    )
    if max(event["seconds"] - at, at - event.get("settled_at", event["until"])) > 1:
        raise ValueError("No event within one second. Inspect ref show.")
    return event


def match(data, at, paths, lib, top, shape=None, diverse=False):
    event = nearest(data, at)
    anchor = event.get("settle_end", event["end"])
    before = [s for s in data["samples"] if s[0] < event["start"]]
    after = [s for s in data["samples"] if s[0] >= anchor]
    if not before or not after:
        raise ValueError("Reference needs visible frames on both sides")
    targets = np.array([before[-1], after[0]])
    margin = max(0.25, event.get("settled_at", event["until"]) - event["seconds"])
    clips = ((path, index(lib, path)) for path in paths)
    pairs = rank_pairs(targets, clips, {data["id"]}, margin, top, shape, diverse)
    if not pairs:
        raise ValueError("Need two distinct usable clips with sufficient handles")
    return pairs


def rank_pairs(targets, clips, excluded, margin, top, shape, diverse):
    sides = [[], []]
    seen = set(excluded)
    for path, clip in clips:
        if clip["id"] in seen or (shape and clip["shape"] != shape):
            continue
        seen.add(clip["id"])
        samples = np.array(clip["samples"])
        valid = (samples[:, 1] >= margin) & (samples[:, 1] <= clip["duration"] - margin)
        for change in clip["events"]:
            valid &= (samples[:, 1] < change["seconds"] - margin) | (
                samples[:, 1] > change.get("settled_at", change["until"]) + margin
            )
        samples = samples[valid]
        if not len(samples):
            continue
        for target, side in zip(targets, sides):
            spatial = abs(samples[:, 3:] - target[3:]).mean(axis=1)
            movement = abs(samples[:, 2] - target[2])
            score = spatial + 1.5 * movement
            j = score.argmin()
            side.append(
                {
                    "id": clip["id"],
                    "name": path.name,
                    "shape": clip["shape"],
                    "frame": int(samples[j, 0]),
                    "seconds": float(samples[j, 1]),
                    "rgb_error": round(float(spatial[j]), 2),
                    "motion_error": round(float(movement[j]), 2),
                    "cost": round(float(score[j]), 2),
                }
            )
    limit = 4 * top if diverse else top + 1
    a, b = [sorted(side, key=lambda x: x["cost"])[:limit] for side in sides]
    pairs = [
        dict(out=x, **{"in": y}, cost=round(x["cost"] + y["cost"], 2))
        for x in a
        for y in b
        if x["id"] != y["id"]
    ]
    pairs.sort(key=lambda x: x["cost"])
    if not diverse:
        return pairs[:top]
    # Prefer new source material, then lower cost. Do not count reversals twice.
    used, result = set(), []

    def sources(pair):
        return {pair["out"]["id"], pair["in"]["id"]}

    while pairs and len(result) < top:
        pick = min(pairs, key=lambda p: len(used & sources(p)))
        used.update(sources(pick))
        result.append(pick)
        pairs = [p for p in pairs if sources(p) != sources(pick)]
    return result


def summary(data):
    info = {
        k: data[k]
        for k in (
            "id",
            "role",
            "name",
            "source",
            "note",
            "platform",
            "cue",
            "lookup",
            "title",
            "evidence",
            "observed",
            "proposal",
            "local",
            "frames",
            "duration",
            "shape",
        )
        if k in data
    }
    if "events" in data:
        info["counts"] = {
            kind: sum(e["kind"] == kind for e in data["events"])
            for kind in ("cut", "flash", "grid")
        }
    return info


def files(paths):
    for path in paths:
        if path.is_dir():
            yield from sorted(
                p
                for p in path.rglob("*")
                if not p.is_symlink()
                and p.suffix.lower() in FORMATS
                and not p.name.startswith(".")
            )
        else:
            yield path


def run(args):
    lib = args.library.expanduser().resolve()
    if lib.is_relative_to(Path(__file__).resolve().parent):
        raise ValueError("Keep the private library outside the application")
    for folder in (lib, *lib.parents):
        if (folder / ".git").exists():
            check = subprocess.run(
                ["git", "-C", str(folder), "check-ignore", "-q", "--", str(lib) + "/"],
                check=False,
            )
            if check.returncode:
                raise ValueError("Use a library outside Git or a Git-ignored directory")
            break
    if args.action == "learn":
        import visual_learning

        return visual_learning.run(args, lib)
    if args.action == "scout":
        import scout

        return scout.run(args, lib)
    if args.action == "add":
        if args.input.startswith("https://"):
            if args.source:
                raise ValueError("--source accompanies a local file")
            source = link(args.input)
            key = hashlib.sha256(source.encode()).hexdigest()[:24]
            data = (
                read(lib, key)
                if (lib / (key + ".json")).exists()
                else {"schema": SCHEMA, "id": key, "role": "bookmark", "source": source}
            )
        else:
            source = link(args.source) if args.source else None
            data = index(lib, Path(args.input))
            data["role"] = "reference"
            if source:
                data["source"] = source
        if args.note is not None:
            data["note"] = args.note
        save(lib, data)
        return summary(data)
    if args.action == "list":
        results = []
        for p in sorted(lib.glob("*.json")):
            if not re.fullmatch("[a-f0-9]{24}", p.stem):
                continue
            item = summary(read(lib, p.stem))
            if (
                item["role"] != "candidate"
                and args.find.casefold()
                in json.dumps(item, ensure_ascii=False).casefold()
            ):
                results.append(item)
        return results
    data = read(lib, args.id)
    result = summary(data)
    if args.at is not None:
        result["event"] = nearest(data, args.at)
    elif "events" in data:
        result["events"] = data["events"][args.offset : args.offset + 10]
    if getattr(args, "strip", None):
        if args.at is None:
            raise ValueError("--strip requires --at")
        result["filmstrip"] = str(strip(lib, data, result["event"], args.strip))
    if args.action == "match":
        result["pairs"] = match(
            data, args.at, files(args.clips), lib, args.top, args.shape, args.diverse
        )
    return result


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="./cinegabai ref", description=__doc__)
    parser.add_argument(
        "--library",
        type=Path,
        default=Path(os.getenv("CINEGABAI_LIBRARY", "~/Movies/TravelAgent/references")),
    )
    commands = parser.add_subparsers(dest="action", required=True)
    import scout

    import visual_learning

    scout.configure(commands)
    visual_learning.configure(commands)
    add = commands.add_parser(
        "add", help="Analyze a local video or bookmark a social URL"
    )
    add.add_argument("input")
    add.add_argument("--source")
    add.add_argument("--note")
    commands.add_parser("list", help="Search saved references").add_argument(
        "--find", default=""
    )
    show = commands.add_parser(
        "show", help="Inspect ten events or one near a time in seconds"
    )
    show.add_argument("id")
    show.add_argument(
        "--strip",
        type=Path,
        metavar="ORIGINAL",
        help="Save a private filmstrip near --at",
    )
    show.add_argument("--offset", type=int, default=0)
    show.add_argument("--at", type=float)
    pairs = commands.add_parser("match", help="Rank outgoing and incoming camera shots")
    pairs.add_argument("id")
    pairs.add_argument("clips", nargs="+", type=Path)
    pairs.add_argument("--at", type=float, required=True)
    pairs.add_argument(
        "--diverse",
        action="store_true",
        help="Prioritize unused sources and suppress reversals",
    )
    pairs.add_argument("--shape", choices=["vertical", "wide", "square"])
    pairs.add_argument(
        "--top", type=int, choices=range(1, 21), default=3, metavar="1..20"
    )
    try:
        print(
            json.dumps(
                run(parser.parse_args()), ensure_ascii=False, separators=(",", ":")
            )
        )
    except (ValueError, OSError, KeyError, av.error.FFmpegError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
