"""Cue-specific reference notes and technique-based local shot suggestions."""

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import numpy as np

import reference as ref


def parse(url):
    u = urlsplit(ref.link(url))
    raw = urlsplit(url)
    if u.netloc in ("youtu.be", "www.youtube.com", "m.youtube.com", "youtube.com"):
        pattern = (
            r"/([a-zA-Z0-9_-]{11})/?"
            if u.netloc == "youtu.be"
            else r"/(?:shorts|embed|live)/([a-zA-Z0-9_-]{11})/?"
        )
        video = re.fullmatch(pattern, u.path)
        if not video:
            raise ValueError("Expected a YouTube video")
        query = parse_qs(raw.query + "&" + raw.fragment)
        marker = query.get("t", query.get("start", [None]))[0]
        seconds = None
        if marker:
            m = re.fullmatch(r"(?:(\d{1,4})h)?(?:(\d{1,5})m)?(?:(\d{1,7})s?)?", marker)
            if not m:
                raise ValueError("Invalid video cue")
            seconds = sum(
                int(n or 0) * scale for n, scale in zip(m.groups(), (3600, 60, 1))
            )
        return "youtube", "https://youtu.be/" + video[1], seconds
    if u.netloc.endswith("instagram.com") and re.fullmatch(
        r"/(?:reel|reels|p)/[\w-]+/?", u.path
    ):
        return "instagram", "https://www.instagram.com" + u.path.rstrip("/") + "/", None
    if u.netloc.endswith("tiktok.com") and (
        re.fullmatch(r"/@[\w.-]+/video/\d+/?|/t/[\w-]+/?", u.path)
        or (
            u.netloc in ("vm.tiktok.com", "vt.tiktok.com")
            and re.fullmatch(r"/[\w-]+/?", u.path)
        )
    ):
        return "tiktok", u.geturl(), None
    raise ValueError("Expected a public Reel, post or TikTok video")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def probe(platform, source):
    # Only anonymous, fixed-provider metadata. Instagram uses visible playback.
    if platform == "instagram":
        return None
    if platform == "youtube":
        source = "https://www.youtube.com/watch?v=" + source.rsplit("/", 1)[1]
    endpoint = "https://www." + platform + ".com/oembed?"
    try:
        with build_opener(NoRedirect).open(
            endpoint + urlencode({"url": source, "format": "json"}), timeout=8
        ) as response:
            result = json.loads(response.read(65536))
            title = result.get("title") if isinstance(result, dict) else None
            if isinstance(title, str):
                return " ".join(title.split())[:180]
    except (OSError, ValueError):
        pass
    return None


def record(lib, url, online=False, observed=None, at=None, technique=None):
    platform, source, cue = parse(url)
    if at is not None:
        if not 0 <= at < 10**7:
            raise ValueError("Invalid seconds")
        cue = float(at)
    cue = float(cue) if cue is not None else None
    key = hashlib.sha256(f"scout:{source}:{cue}".encode()).hexdigest()[:24]
    data = (
        ref.read(lib, key)
        if (lib / (key + ".json")).exists()
        else {
            "id": key,
            "schema": ref.SCHEMA,
            "role": "bookmark",
            "source": source,
            "platform": platform,
            "cue": cue,
            "evidence": "link",
        }
    )
    if online:
        title = probe(platform, source)
        data["lookup"] = "ok" if title else "use player"
        if title:
            data["title"] = title
            if not data.get("observed"):
                data["evidence"] = "metadata"
    if observed is not None:
        if not observed.strip() or len(observed) > 400:
            raise ValueError("Describe visible playback in 1 to 400 characters")
        data.update(observed=observed, evidence="reported playback")
    if technique:
        data["proposal"] = technique
    ref.save(lib, data)
    return ref.summary(data)


def rank(clips, technique):
    # Heuristics only. A divided composition is a proxy for a maskable edge.
    candidates = {}
    for clip in clips:
        if clip["id"] in candidates:
            continue
        best = None
        for frame, t, motion, *rgb in clip["samples"]:
            if min(t, clip["duration"] - t) < 0.4 or any(
                e["seconds"] - 0.4 <= t <= e.get("settled_at", e["until"]) + 0.4
                for e in clip["events"]
            ):
                continue
            light = np.array(rgb).reshape(3, 3, 3).mean(axis=2)
            edge = float(abs(np.diff(light, axis=1)).mean())
            sky = float(light[0].std())
            score = {
                "split": edge - 2 * motion,
                "overlay": -sky - motion,
                "blur": motion,
            }[technique]
            if best is None or score > best[0]:
                best = (
                    score,
                    {
                        "name": clip["name"],
                        "frame": frame,
                        "seconds": t,
                        "change": motion,
                    },
                )
        if best:
            candidates[clip["id"]] = best
    ordered = [v[1] for v in sorted(candidates.values(), key=lambda v: -v[0])]
    if len(ordered) < 2:
        raise ValueError("Need two distinct clips with clear handles")
    return [{"out": a, "in": b} for a, b in zip(ordered[:6:2], ordered[1:6:2])]


def configure(commands):
    cmd = commands.add_parser(
        "scout", help="Study a social link and propose local shot pairs"
    )
    cmd.add_argument("url")
    cmd.add_argument("--at", type=float, help="Override link cue in seconds")
    cmd.add_argument(
        "--probe", action="store_true", help="Request public provider metadata"
    )
    cmd.add_argument("--observed", help="Agent or editor report from visible playback")
    cmd.add_argument("--technique", choices=["split", "blur", "overlay"])
    cmd.add_argument(
        "--sample",
        action="store_true",
        help="Use yt-dlp for an authorized silent 8-second sample",
    )
    cmd.add_argument("--video", type=Path, help="Authorized local copy or excerpt")
    cmd.add_argument(
        "--offset", type=float, default=0, help="Source second at excerpt start"
    )
    cmd.add_argument("--clips", type=Path, nargs="+")
    cmd.add_argument("--shape", choices=["wide", "vertical", "square"])


def local_event(data, cue, offset):
    if cue is None or not 0 <= offset <= cue or cue - offset >= data["duration"]:
        raise ValueError("Set --at within the local video and check --offset")
    try:
        event = ref.nearest(data, cue - offset)
    except ValueError:
        event = None
    return {"id": data["id"], "at": cue - offset, "event": event}


def run(args, lib):
    sample = getattr(args, "sample", False)
    video_path, offset = args.video, args.offset
    at = args.at
    if sample:
        if video_path or offset:
            raise ValueError("--sample cannot be combined with --video or --offset")
        _, source, cue = parse(args.url)
        if at is None:
            at = cue or 0
    result = record(lib, args.url, args.probe, args.observed, at, args.technique)
    if sample:
        from sample_video import capture

        video_path, offset, cached = capture(lib, source, float(at))
    if video_path:
        video = ref.index(lib, video_path)
        local = local_event(video, result["cue"], offset)
        video["role"] = "reference"
        ref.save(lib, video)
        result["local"] = local
        ref.save(lib, {**result, "schema": ref.SCHEMA})
    if sample:
        result["sample"] = {
            "path": str(video_path),
            "offset": offset,
            "cached": cached,
            "duration": video["duration"],
            "audio": False,
        }
    if args.clips:
        if not result.get("proposal"):
            raise ValueError("Choose a technique for local proposals")
        clips = (ref.index(lib, p) for p in ref.files(args.clips))
        result["suggestions"] = rank(
            (
                c
                for c in clips
                if c["id"] != result.get("local", {}).get("id")
                and (not args.shape or c["shape"] == args.shape)
            ),
            result["proposal"],
        )
    return result
