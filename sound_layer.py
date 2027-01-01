"""Offline, library-first sound effects. All times are zero-based timeline frames."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from fractions import Fraction
from pathlib import Path

import numpy as np

RATE = 48000
HOME = Path(os.getenv("CINEGABAI_AUDIO_HOME", Path.home() / ".local/share/cinegabai-audio/current"))
REAL = HOME / "real/skills/real-sfx/scripts"
DB = Path(
    os.getenv("CINEGABAI_SOUND_DB", Path.home() / ".local/share/cinegabai-audio/library.json")
)
INTENTS = {
    "grid": "staggered mechanical clicks",
    "split": "dry snap",
    "album": "paper flick",
    "shutter": "camera shutter",
    "route": "map rustle",
    "whip": "air whoosh",
    "tides": "water wash",
    "ripple": "water drop",
    "ember": "fire crackle",
    "burn": "film flutter",
    "zoom": "soft air rush",
    "flash": "short click",
}


def load(p):
    return json.loads(Path(p).read_text())


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    temp.replace(p)


def sample(frame, fps):
    return round(int(frame) * RATE / Fraction(str(fps)))


def write(p, x):
    if not np.isfinite(x).all() or abs(x).max() > 1:
        raise ValueError("unsafe audio")
    with Path(p).open("xb") as f, wave.open(f, "wb") as w:
        w.setparams((2, 2, RATE, 0, "NONE", ""))
        w.writeframes(np.rint(x * 32767).astype("<i2").tobytes())


def decode(p, seconds):
    b = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-i",
            str(Path(p).resolve()),
            "-vn",
            "-t",
            str(seconds),
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(b, "<f4").reshape(-1, 2)
    if not len(x) or not np.isfinite(x).all():
        raise ValueError("invalid audio")
    return x


def clear(root, row):
    p = (root / row["file"]).resolve()
    if (
        not p.is_relative_to(root.resolve())
        or not p.is_file()
        or p.suffix.lower() != ".wav"
        or not row.get("source", "").strip()
        or row.get("license") not in ("user-local", "CC0", "CC-BY", "generated")
        or row["license"] == "CC-BY"
        and not row.get("credit", "").strip()
    ):
        raise ValueError("Missing rights, credit or local WAV")
    return p


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def library():
    return load(DB) if DB.exists() else {"roots": [], "rows": [], "auditions": {}}


def register(folder, source, rights):
    # Only explicitly selected effects folders. Never walk the entire machine.
    root = folder.expanduser().resolve(strict=True)
    entries = (
        load(root / "rights.json")
        if rights
        else [
            {"file": str(p.relative_to(root)), "source": source, "license": "user-local"}
            for p in sorted(root.rglob("*"))
            if p.suffix.lower() == ".wav" and not p.name.startswith(".")
        ]
    )
    if not entries:
        raise ValueError("No WAV effects selected")
    db = library()
    old = {r["path"]: r for r in db["rows"]}
    rows = []
    for entry in entries:
        p = clear(root, entry)
        info = p.stat()
        stamp = [info.st_size, info.st_mtime_ns]
        prev = old.get(str(p), {})
        sha = prev["sha"] if prev.get("stamp") == stamp else digest(p)
        rows.append(
            {
                "path": str(p),
                "root": str(root),
                "file": entry["file"],
                "sha": sha,
                "stamp": stamp,
                "source": entry["source"],
                "license": entry["license"],
                "credit": entry.get("credit"),
                "tags": entry.get("tags", ""),
                "fallback": rights,
                "features": prev.get("features") if prev.get("sha") == sha else None,
            }
        )
    db["rows"] = [r for r in db["rows"] if r["root"] != str(root)] + rows
    db["roots"] = list(dict.fromkeys(db["roots"] + [str(root)]))
    save(DB, db)
    return status(db)


def status(db):
    return {
        "libraries": len(db["roots"]),
        "effects": len(db["rows"]),
        "unavailable": sum(not Path(r).is_dir() for r in db["roots"]),
        "first_use": not (db.get("declined") or any(not r["fallback"] for r in db["rows"])),
        "primary": sum(not r["fallback"] for r in db["rows"]),
    }


def shortlist(rows, used):
    choices = []
    seen = set(used)
    for r in rows:
        if r["sha"] not in seen:
            choices.append(r)
            seen.add(r["sha"])
        if len(choices) == 3:
            break
    return choices


def words(s):
    return set(re.findall("[a-z]{3,}", s.lower())) - {"wav", "and", "the", "with"}


def no_library():
    db = library()
    if status(db)["primary"]:
        raise ValueError("Existing libraries are already registered")
    db["declined"] = True
    save(DB, db)
    return status(db)


def overlap(query, r):
    return len(words(query) & words(r["file"] + " " + r["tags"]))


def candidates(db, query, used, fallback):
    if not words(query):
        raise ValueError("Describe the effect")
    pool = [r for r in db["rows"] if r["fallback"] == fallback and r["sha"] not in used]
    if not pool:
        raise ValueError("No unused sounds in this tier. Review library or leave silence.")
    pool.sort(key=lambda r: overlap(query, r), reverse=True)
    pool = pool[:12]
    if any("path" in r and not Path(r["path"]).is_file() for r in pool):
        raise ValueError("A library is offline. Reconnect it or review the gap.")
    return pool


def rank(db, query, used, fallback=False):
    import earshot
    from build_index import describe

    pool = candidates(db, query, used, fallback)
    for r in pool:
        p = Path(r["path"])
        info = p.stat()
        if [info.st_size, info.st_mtime_ns] != r["stamp"] and digest(p) != r["sha"]:
            raise ValueError("Source changed. Reindex before use.")
        if not r["features"]:
            data = describe(({"name": "local"}, Path(r["root"]), p), False)
            if not data:
                raise ValueError("Unreadable WAV")
            r["features"] = {
                k: data.get(k) for k in ("duration", "role", "peak_db", "mean_db", "peak_time")
            }
    key = hashlib.sha256(
        json.dumps(
            [
                earshot.__version__,
                os.getenv("EARSHOT_CLAP"),
                os.getenv("EARSHOT_CLAP_REVISION"),
                query,
                [r["sha"] for r in pool],
            ]
        ).encode()
    ).hexdigest()
    if key not in db["auditions"]:
        result = earshot.rank([r["path"] for r in pool], query)["results"]
        scores = {x["path"]: x["z"] for x in result}
        db["auditions"][key] = [scores[r["path"]] for r in pool]
        save(DB, db)
    scored = [dict(r, z=z) for r, z in zip(pool, db["auditions"][key], strict=True)]
    return shortlist(
        sorted(
            scored,
            key=lambda r: (
                overlap(query, r) == len(words(query)),
                r["z"] + min(2, overlap(query, r)) * 0.5,
            ),
            reverse=True,
        ),
        used,
    )


def brief(rows):
    return [{"file": r["file"], "id": r["sha"][:12], "z": r["z"]} for r in rows]


def hyper(report):
    if report.get("sound",{}).get("action") in ("keep","silence","duck"):
        return None
    intent = INTENTS.get(report["effect"])
    if not intent:
        from transitions import recipe
        try:
            intent = recipe(report["effect"])["sound"]
        except ValueError:
            return None
    if intent and report.get("silent") is True:
        return {"frame": report["cue"], "query": intent, "origin": report["effect"]}


def protect(clean, stems, ranges, fps, *, return_gain=False):
    env = np.ones(len(clean))
    for a, b in ranges:
        start, end = sample(a, fps), sample(b, fps)
        if not 0 <= start < end <= len(env):
            raise ValueError("Invalid protection range")
        l, r = max(0, start - 2400), min(end + 7200, len(env))
        env[l:r] = np.minimum(
            env[l:r], np.interp(np.arange(l, r), [l, start, end, r], [1, 0, 0, 1])
        )
        env[start:end] = 0
    if not stems:
        return []
    total = abs(sum(stems)).max(axis=1) * env
    room = np.maximum(0, 0.95 - abs(clean).max(axis=1))
    # Bound the gain locally. Both endpoints of each 10 ms block respect
    # its tightest sample, so interpolation cannot overshoot the ceiling.
    safe = np.minimum(1, np.divide(room, total, out=np.ones_like(total), where=total > 0))
    edges = np.arange(0, len(clean), RATE // 100)
    blocks = np.minimum.reduceat(safe, edges)
    knots = np.minimum(np.r_[1, blocks], np.r_[blocks, 1])
    gain = np.interp(np.arange(len(clean)), np.r_[edges, len(clean)], knots)
    if return_gain:
        return env * gain
    return [x * (env * gain)[:, None] for x in stems]


def spot(video, reports=()):
    import av
    from speech_map import band_db, segments

    motion = []
    with av.open(str(video)) as src:
        stream = src.streams.video[0]
        fps = str(stream.average_rate)
        prev = None
        for frame in src.decode(stream):
            if len(motion) >= float(Fraction(fps)) * 120:
                raise ValueError("Use a review excerpt up to 120 seconds")
            img = frame.reformat(96, 54, format="gray").to_ndarray().astype(float)
            motion.append(float(abs(img - prev).mean()) if prev is not None else 0.0)
            prev = img
    count = len(motion)
    n = sample(count, fps)
    signal = decode(video, n / RATE + 0.1)
    rms = np.array(
        [
            np.sqrt(np.mean(x * x)) if len(x) else 0
            for x in (signal[sample(i, fps) : sample(i + 1, fps)] for i in range(count))
        ]
    )
    onset = np.maximum(0, np.diff(rms, prepend=0))
    strength = motion / (np.percentile(motion, 95) + 0.01) + np.minimum(
        1, onset / (np.percentile(onset, 95) + 1e-5)
    )
    rate = float(Fraction(fps))
    ranges = [
        [max(0, int(a * rate)), min(count, int(np.ceil(b * rate)))]
        for a, b in segments(band_db(video))[0]
        if a * rate < count
    ]
    cues = [x for x in map(hyper, reports) if x]
    for i in np.argsort(-strength):
        if len(cues) >= 8 or strength[i] < 1:
            break
        if (
            motion[i] < 4
            or min(i, count - i) < rate * 0.3
            or any(abs(i - c["frame"]) < rate * 1.4 for c in cues)
        ):
            continue
        cues.append(
            {
                "frame": int(i),
                "origin": "picture+onset" if onset[i] > 0.005 else "picture",
                "busy": any(a <= i < b for a, b in ranges),
            }
        )
    return {
        "fps": fps,
        "frames": count,
        "protect": ranges,
        "video_sha": digest(Path(video)),
        "cues": sorted(cues, key=lambda c: c["frame"]),
    }


def build(video, plan, out, selector=None):
    if "video_sha" in plan and digest(Path(video)) != plan["video_sha"]:
        raise ValueError("Picture changed. Refresh spotting")
    fps = plan["fps"]
    n = sample(plan["frames"], fps)
    if not 0 < n <= RATE * 120:
        raise ValueError("Use a review excerpt up to 120 seconds")
    clean = decode(video, n / RATE + 0.2)
    if abs(len(clean) - n) > sample(1, fps) + 1024:
        raise ValueError("Check timeline length")
    clean = np.pad(clean[:n], ((0, max(0, n - len(clean))), (0, 0)))
    if selector is None:
        db = library()
        if status(db)["first_use"]:
            raise ValueError("Choose a library or no-library first")
    buses = [np.zeros_like(clean), np.zeros_like(clean)]
    used, ledger = set(), []
    for cue in plan["cues"]:
        if selector is not None:
            pick = selector(cue, used)
            if pick is None:
                continue
            fallback = pick["license"] == "generated"
        else:
            query = cue["query"]
            fallback = bool(cue.get("gap"))
            if fallback and not str(cue["gap"]).strip():
                raise ValueError("Explain the library gap")
            choices = rank(db, query, used, fallback)
            matches = [
                r
                for r in choices
                if r["file"] == cue.get("file") and r["sha"][:12] == cue.get("id")
            ]
            if len(matches) != 1:
                raise ValueError("Audition changed, review shortlist")
            pick = matches[0]
        if digest(Path(pick["path"])) != pick["sha"]:
            raise ValueError("Recording changed, reindex and audition")
        used.add(pick["sha"])
        length = float(cue.get("seconds", 1))
        gain = float(cue.get("db", -30))
        if not 0.05 <= length <= 8 or not -80 <= gain <= -12:
            raise ValueError("Check seconds and peak dB")
        x = decode(pick["path"], length).copy()
        if len(x) < 960:
            raise ValueError("Effect too short")
        x *= np.minimum(
            1, np.minimum(np.arange(len(x)) / 240, np.arange(len(x))[::-1] / (len(x) * 0.2))
        )[:, None]
        peak = abs(x).max()
        if peak < 1e-5:
            raise ValueError("Silent effect")
        x *= 10 ** (gain / 20) / peak
        anchor = int(np.argmax(abs(x).max(axis=1)))
        start = sample(cue["frame"], fps) - anchor
        if start < 0 or start + len(x) > n:
            raise ValueError("Effect needs more handles")
        bus = int(fallback)
        if any(
            r["bus"] == bus and r["start"] < start + len(x) and r["end"] > start for r in ledger
        ):
            raise ValueError("Separate overlapping effects on the same bus")
        buses[bus][start : start + len(x)] += x
        ledger.append(
            {
                "cue": cue,
                "source": pick["source"],
                "file": pick["file"],
                "sha": pick["sha"],
                "credit": pick["credit"],
                "license": pick["license"],
                "z": pick["z"],
                "bus": bus,
                "start": start,
                "end": start + len(x),
                "anchor": anchor,
            }
        )
    stems = protect(clean, buses, plan["protect"], fps)
    mix = clean + sum(stems)
    out.mkdir(parents=True, exist_ok=False)
    names = (
        ("Recordings", "Design", "Clean", "Mix")
        if selector
        else ("Library", "Details", "Clean", "Mix")
    )
    for name, x in zip(names, [*stems, clean, mix], strict=True):
        write(out / (name + ".wav"), x)
    for r in ledger:
        r["peak_db"] = round(
            float(20 * np.log10(max(1e-9, abs(stems[r["bus"]][r["start"] : r["end"]]).max()))), 1
        )
    for event in ledger:
        event["status"] = "suppressed" if event["peak_db"] < -90.3 else "rendered"
    save(
        out / "ledger.json",
        {"fps": fps, "samples": n, "protect": plan["protect"], "events": ledger},
    )
    return {"samples": n, "unique": len(used), "peaks": [r["peak_db"] for r in ledger]}


def levels(p):
    proc = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-i",
            str(p),
            "-vn",
            "-af",
            "loudnorm=print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stderr[proc.stderr.rindex("{") :])
    return {k: float(data["input_" + k]) for k in ("i", "tp", "lra")}


def review(out, query):
    import earshot

    paths = [out / (k + ".wav") for k in ("Clean", "Mix")]
    stats = list(map(levels, paths))
    target = min(r["i"] for r in stats)
    if not np.isfinite(target):
        raise ValueError("Cannot match silent mixes")
    for name, p, r in zip("AB", paths, stats, strict=True):
        write(out / (name + ".wav"), decode(p, 121) * 10 ** ((target - r["i"]) / 20))
    tests = []
    for event in load(out / "ledger.json")["events"]:
        t = (event["start"] + event["anchor"]) / RATE
        start = max(0, t - 0.65)
        end = min(t + 1, load(out / "ledger.json")["samples"] / RATE)
        result = earshot.ab(
            str(out / "A.wav"),
            str(out / "B.wav"),
            query=query,
            a_start=start,
            a_end=end,
            b_start=start,
            b_end=end,
        )
        tests.append(
            {"t": round(t, 3), "cos": result["cosine_ab"], "match": result["query"]["closer"]}
        )
    report = {"clean": stats[0], "mix": stats[1], "events": tests}
    save(out / "review.json", report)
    return report


def setup():
    os.umask(0o077)
    os.environ.update(EARSHOT_OFFLINE="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    os.environ["PATH"] += os.pathsep + str(
        Path.home() / ".local/share/cinegabai-hf/node_modules/.bin"
    )
    sys.path.insert(0, str(REAL))


def main():
    setup()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("no-library")
    sub.add_parser("doctor")
    add = sub.add_parser("add")
    add.add_argument("folder", type=Path)
    add.add_argument("--user-local", required=True, help="Confirmed private SFX source label")
    sub.add_parser("fallback").add_argument("folder", type=Path)
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--gap", help="Explain why library sounds are unsuitable")
    scan = sub.add_parser("spot")
    scan.add_argument("video", type=Path)
    scan.add_argument("--fx", action="append", type=Path, default=[])
    make = sub.add_parser("make")
    make.add_argument(
        "effect", choices=["paper flick", "soft whoosh", "wood knock", "water drop", "soft click"]
    )
    make.add_argument("out", type=Path)
    make.add_argument("--gap", required=True)
    mix = sub.add_parser("mix")
    mix.add_argument("video", type=Path)
    mix.add_argument("plan", type=Path)
    mix.add_argument("out", type=Path)
    ab = sub.add_parser("review")
    ab.add_argument("out", type=Path)
    ab.add_argument("query")
    from zero_sfx import arguments, run

    arguments(sub)
    a = parser.parse_args()
    if a.cmd == "zero":
        return run(a)
    if a.cmd == "doctor":
        import earshot
        from earshot.doctor import models

        return {
            "earshot": earshot.__version__,
            "real": (REAL / "build_index.py").is_file(),
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "models": models(),
        }
    if a.cmd == "no-library":
        return no_library()
    if a.cmd == "status":
        return status(library())
    if a.cmd in ("add", "fallback"):
        return register(a.folder, getattr(a, "user_local", None), a.cmd == "fallback")
    if a.cmd == "search":
        if a.gap is not None and (not a.gap.strip() or status(library())["first_use"]):
            raise ValueError("Check existing libraries first and describe the gap")
        return brief(rank(library(), a.query, set(), bool(a.gap)))
    if a.cmd == "spot":
        return spot(a.video, [load(p) for p in a.fx])
    if a.cmd == "make":
        from earshot.make import make

        if not a.gap.strip() or status(library())["first_use"]:
            raise ValueError("Check existing libraries first")
        if a.out.exists() or a.out.suffix != ".wav":
            raise ValueError("Choose a new WAV")
        make(a.effect, str(a.out), seed=42)
        return {"file": a.out.name, "license": "generated", "source": "Earshot seed 42 " + a.effect}
    if a.cmd == "mix":
        return build(a.video, load(a.plan), a.out)
    return review(a.out, a.query)


if __name__ == "__main__":
    print(json.dumps(main(), separators=(",", ":")))
