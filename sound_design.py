"""Private role stems and decoded proof checks for an approved story."""

import argparse
import hashlib
import json
import math
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

import music_cut
from sound_layer import RATE, clear, digest, load, protect, sample, save, write
from story_cut import picture, verify

sys.path.insert(
    0, str(Path(__file__).parent / "skills/cinematic-sound-designer/scripts")
)
from refine import apply
from soundcheck import load as soundcheck_load
from soundcheck import measure

ROLES = (
    "Dialogue",
    "Location",
    "Ambience",
    "Foley",
    "Transitions",
    "Accents",
    "Music",
    "Score",
)
DETAILS = ROLES[3:6]


def lock(report):
    data = [
        picture(report),
        report["spec"]["revision"],
        report["fps"],
        report["frames"],
        report["spec"].get("music"),
        report.get("music"),
        [s["protect"] for s in report["shots"]],
    ]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def decide(frame, accents, quiet, voices, present):
    if any(a <= frame < b for a, b in quiet):
        return "silence"
    if any(a <= frame < b for a, b in voices):
        return "duck"
    if present or any(abs(frame - t) <= 2 for t in accents):
        return "keep"
    return "add"


def spot(plan, frames, bed, *, actions=None):
    """Suggest actions from the actual stereo bed before approving any new layer."""
    if bed.ndim != 2 or bed.shape[1] != 2 or not np.isfinite(bed).all():
        raise ValueError("Supply the stereo bed")
    notes = []
    for frame in frames:
        i = sample(frame, plan["fps"])
        if not 0 <= i < len(bed):
            raise ValueError("Cue outside stereo bed")
        before = bed[max(0, i - 6000) : max(0, i - 1200)]
        around = bed[max(0, i - 1200) : i + 2400]
        rms = lambda x: float(np.sqrt(np.mean(x * x))) if len(x) else 0
        present = rms(around) > max(0.003, 1.8 * rms(before))
        action = decide(
            frame, plan["accents"], plan["protect"], plan["voices"], present
        )
        evidence = (actions or {}).get(frame, "").strip()
        if action == "add" and not evidence:
            action = "audition"
        notes.append(
            {
                "frame": frame,
                "action": action,
                "existing_attack": present,
                "evidence": evidence,
            }
        )
    return notes


def draft(report):
    verify(report, picture(report))
    sheet = report["spec"].get("music", {})
    marks = report.get("music", {}).get("markers", [])
    accents = [
        m["frame"]
        for m in marks
        if m["confirmed"] and m["role"] in ("drop", "downbeat", "return")
    ]
    quiet = [
        [m["frame"], min(report["frames"], m.get("until", m["frame"] + 1))]
        for m in marks
        if m["confirmed"] and m["role"] == "rest"
    ]
    voices = [list(w) for w in sheet.get("voices", [])]
    return {
        "version": 1,
        "lock": lock(report),
        "revision": report["spec"]["revision"],
        "fps": str(sheet.get("fps", report["fps"])),
        "frames": report["frames"],
        "voices": voices,
        "protect": quiet,
        "accents": accents,
        "events": [],
        "suggestions": [
            {
                "frame": j["frame"],
                "action": decide(j["frame"], accents, quiet, voices, False).replace(
                    "add", "audition"
                ),
            }
            for j in report["joins"]
        ],
    }


def asset(path, license, source, credit=""):
    path = Path(path).resolve(strict=True)
    row = {"source": source, "license": license, "credit": credit, "file": path.name}
    clear(path.parent, row)
    return dict(row, path=str(path), sha=digest(path))


def read(path):
    return soundcheck_load(path).T


def profile(x):
    """Flag possible rumble, clipping or cancellation for listening, never infer speech."""
    if not len(x) or x.ndim != 2 or x.shape[1] != 2 or not np.isfinite(x).all():
        raise ValueError("Supply finite stereo samples")
    power = float(np.mean(x.astype(float) ** 2))
    n = min(len(x), RATE * 10)
    spectrum = abs(np.fft.rfft(x[:n] * np.hanning(n)[:, None], axis=0)) ** 2
    low = float(spectrum[: round(90 * n / RATE)].sum() / max(1e-12, spectrum.sum()))
    return {
        "audible": power > 1e-9,
        "rms_db": round(float(10 * np.log10(max(1e-12, power))), 2),
        "mono_risk": bool(power > 1e-9 and np.mean(x.mean(axis=1) ** 2) < 0.2 * power),
        "low_band_risk": low > 0.6,
        "peak_risk": bool(abs(x).max() > 0.99),
    }


def camera(path, first, n):
    """Decode on the video clock, preserving nonzero audio PTS and stereo."""
    out = np.full((n, 2), np.nan, dtype=np.float32)
    with av.open(str(path)) as c:
        if not c.streams.audio or not c.streams.video:
            raise ValueError("Missing production audio or picture")
        v = c.streams.video[0]
        zero = round((v.start_time or 0) * v.time_base * RATE)
        res = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)

        def blocks():
            for frame in c.decode(audio=0):
                yield from res.resample(frame)
            yield from res.resample(None)

        for f in blocks():
            if f.pts is None:
                raise ValueError("Missing production clock")
            i = round(f.pts * f.time_base * RATE) - zero - first
            if i >= n:
                break
            a, b = max(0, i), min(n, i + f.samples)
            if b > a:
                out[a:b] = f.to_ndarray().T[a - i : b - i]
    if not np.isfinite(out).all():
        raise ValueError("Missing audio samples or handles")
    return out


def survey(report):
    """Inventory production candidates without approving speech, music or source rights."""
    plan = draft(report)
    fps = plan["fps"]
    if sample(plan["frames"], fps) > RATE * 120:
        raise ValueError("Survey up to 120 seconds")
    plan["production"] = []
    for s in report["shots"]:
        first = sample(s["in"], fps)
        try:
            x = camera(s["path"], first, sample(s["out"], fps) - first)
            info = dict(status="audition", **profile(x))
        except (OSError, ValueError, av.FFmpegError) as exc:
            info = {"status": "unavailable", "reason": str(exc)}
        plan["production"].append(dict(shot=s["id"], **info))
    if "music" in report:
        bed = music_cut.excerpt(
            report["spec"]["music"], report["music"]["origin"], report["frames"]
        ).T
        plan["suggestions"] = spot(plan, [j["frame"] for j in report["joins"]], bed)
    return plan


def location(
    report, shot, rights, reason, *, lead=0, tail=0, role="Location", db=0, fade=2400
):
    """Use checked frames only. Positive lead/tail extend sync into adjacent shots."""
    s = next(s for s in report["shots"] if s["id"] == shot)
    fps = report["spec"].get("music", {}).get("fps", report["fps"])
    at = s["record"] - lead
    return {
        "role": role,
        "action": "bridge" if lead or tail else "add",
        "shot": shot,
        "rights": rights,
        "reason": reason,
        "frame": at,
        "anchor": 0,
        "start": sample(s["in"] - lead, fps),
        "length": sample(s["record"] + s["out"] - s["in"] + tail, fps)
        - sample(at, fps),
        "db": db,
        "fade": fade,
    }


def excerpt(report, e, fps):
    start, n = e["start"], e["length"]
    if "shot" in e:
        s = next((s for s in report["shots"] if s["id"] == e["shot"]), None)
        r = next((r for r in report["rows"] if r["id"] == e["shot"]), None)
        if (
            not s
            or not str(e.get("rights", "")).strip()
            or start < sample(r["in"], fps)
            or start + n > sample(r["out"], fps) + 1
        ):
            raise ValueError("Check production rights and handles")
        if e["role"] in ("Location", "Dialogue"):
            shift = sample(e["frame"], fps) - e["anchor"] - sample(s["record"], fps)
            if abs(start - sample(s["in"], fps) - shift) > 1:
                raise ValueError("Keep production sync")
        x = camera(s["path"], start, n)
    else:
        src = e["source"]
        if asset(src["path"], src["license"], src["source"], src["credit"]) != src:
            raise ValueError("Source changed")
        x = read(src["path"])[start : start + n].copy()
        if len(x) != n:
            raise ValueError("Insufficient source tail")
    if "lowpass" in e:
        hz = e["lowpass"]
        if not 40 <= hz <= 16000:
            raise ValueError("Invalid low-pass cutoff")
        # Short linear phase low-pass, delay compensated on both channels.
        t = np.arange(-512, 513)
        taps = np.sinc(2 * hz * t / RATE) * np.hanning(len(t))
        if len(x) < len(t):
            raise ValueError("Filter needs longer handles")
        x = np.column_stack([np.convolve(ch, taps / taps.sum(), "same") for ch in x.T])
    fade = e.get("fade", 240)
    pan = e.get("pan", 0)
    if not 0 <= fade <= n // 2 or not -1 <= pan <= 1 or not -80 <= e["db"] <= 18:
        raise ValueError("Check gain, pan and fades")
    if fade:
        ramp = np.linspace(0, 1, fade)[:, None]
        x[:fade] *= ramp
        x[-fade:] *= ramp[::-1]
    return x * 10 ** (e["db"] / 20) * np.array([min(1, 1 - pan), min(1, 1 + pan)])


def render(report, plan):
    baseline = draft(report)
    if any(
        plan.get(k) != baseline[k]
        for k in ("version", "lock", "revision", "fps", "frames", "accents")
    ):
        raise ValueError("Stale sound plan")
    fps = plan["fps"]
    n = sample(plan["frames"], fps)
    if not 0 < n <= 120 * RATE:
        raise ValueError("Split into scenes up to 120 seconds")
    for key in ("voices", "protect"):
        if any(w not in plan[key] for w in baseline[key]):
            raise ValueError("Lost protected window")
        for a, b in plan[key]:
            if not 0 <= a < b <= plan["frames"]:
                raise ValueError("Invalid window")
    stems = {}
    ledger = []
    clips = []
    routes = set()
    if "music" in report:
        stems["Music"] = music_cut.excerpt(
            report["spec"]["music"], report["music"]["origin"], report["frames"]
        ).T
    ducks = list(plan["voices"])
    quiet = list(plan["protect"])
    for e in plan["events"]:
        action = e["action"]
        t = e["frame"]
        if (
            type(t) != int
            or not 0 <= t < plan["frames"]
            or not e.get("reason", "").strip()
        ):
            raise ValueError("Explain each cue at a valid frame")
        if action in ("silence", "keep", "duck"):
            if action == "silence":
                if type(e.get("until")) != int or not t < e["until"] <= plan["frames"]:
                    raise ValueError("Supply the end of the silence")
                quiet.append([t, e["until"]])
            if action == "duck":
                if not t < e["until"] <= plan["frames"]:
                    raise ValueError("Invalid duck")
                ducks.append([t, e["until"]])
            ledger.append(dict(e, status=action))
            continue
        role = e["role"]
        if role not in ROLES or role == "Music" or action not in ("bridge", "add"):
            raise ValueError("Unsupported role or action")
        if (
            role in DETAILS
            and decide(t, baseline["accents"], [], [], False) == "keep"
            and not e.get("override", "").strip()
        ):
            raise ValueError("Existing accent needs an explicit layering reason")
        length = e["length"]
        at = sample(t, fps) - e["anchor"]
        if (
            any(type(e[k]) != int for k in ("length", "start", "anchor"))
            or e["start"] < 0
            or not 0 <= e["anchor"] < length
            or at < 0
            or at + length > n
        ):
            raise ValueError("Check contact point and source handles")
        identity = (e.get("shot") or e["source"]["sha"], e["start"], length, at)
        if identity in routes:
            raise ValueError("Duplicate sound routing")
        routes.add(identity)
        x = excerpt(report, e, fps)
        if role not in stems:
            stems[role] = np.zeros((n, 2), np.float32)
        stems[role][at : at + length] += x
        clips.append(x)
        ledger.append(
            dict(e, start=at, source_in=e["start"], end=at + length, status="placed")
        )
    if not stems:
        raise ValueError("No active audio")
    envelopes = {}
    for key, track in stems.items():
        if key != "Dialogue":
            windows = ducks if key in ("Music", "Score") else plan["voices"]
            if windows:
                envelopes[key] = apply(
                    np.ones((2, n), np.float32),
                    voice=[
                        (sample(a, fps) / RATE, sample(b, fps) / RATE)
                        for a, b in windows
                    ],
                    depth=plan.get("duck_db", 6),
                ).T
                stems[key] = track * envelopes[key]
    base = sum(
        (stems[k] for k in ("Music", "Dialogue") if k in stems),
        np.zeros((n, 2), np.float32),
    )
    keys = [k for k in stems if k not in ("Music", "Dialogue")]
    # Apply one shared automation envelope to preserve spatial balance.
    if keys:
        raw = [stems[k] for k in keys]
        gain = protect(base, raw, quiet, fps, return_gain=True)
        for k in keys:
            stems[k] = stems[k] * gain[:, None]
    for e, x in zip((e for e in ledger if e["status"] == "placed"), clips, strict=True):
        a, b = e["start"], e["end"]
        role = e["role"]
        if role != "Dialogue":
            x = x * gain[a:b, None]
            if role in envelopes:
                x *= envelopes[role][a:b]
        peak = float(abs(x).max())
        e.update(
            status="rendered" if peak > 1 / 32767 else "suppressed",
            peak_db=round(float(20 * np.log10(max(peak, 1e-9))), 2),
        )
    return stems, ledger


def build(report, plan, directory):
    directory = Path(directory)
    stems, ledger = render(report, plan)
    mix = sum(stems.values())
    if (
        not np.isfinite(mix).all()
        or max(abs(x).max() for x in [mix, *stems.values()]) > 1
    ):
        raise ValueError("Reduce levels before writing")
    metrics = measure(mix.T, len(mix))
    directory.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for key, x in {**stems, "Mix": mix}.items():
        p = directory / (key + ".wav")
        write(p, x)
        hashes[key] = digest(p)
    manifest = {
        "plan": plan,
        "ledger": ledger,
        "hashes": hashes,
        "meters": metrics,
        "tracks": {k: ROLES.index(k) + 1 for k in stems},
    }
    save(directory / "sound.json", manifest)
    return manifest


def validate(report, manifest):
    """Rebuild from approved inputs, checking each role independently."""
    path = Path(manifest)
    data = load(path)
    stems, ledger = render(report, data["plan"])
    if ledger != data["ledger"] or data["tracks"] != {
        k: ROLES.index(k) + 1 for k in stems
    }:
        raise ValueError("Sound decisions changed")
    if any(e["status"] == "suppressed" and not e.get("allow_silence") for e in ledger):
        raise ValueError("Unresolved suppressed cue")
    mix = sum(stems.values())
    if set(data["hashes"]) != set(stems) | {"Mix"}:
        raise ValueError("Missing or duplicate role")
    for role, x in {**stems, "Mix": mix}.items():
        p = path.parent / (role + ".wav")
        if digest(p) != data["hashes"][role]:
            raise ValueError("Stem changed")
        y = read(p)
        if y.shape != x.shape or np.max(abs(y - x)) > 5e-5:
            raise ValueError("Stem reconstruction failed")
    return mix


def compare(expected, actual):
    """Validate level and timing in 20 ms blocks, including quiet tails."""
    if actual.shape != expected.shape or not np.isfinite(actual).all():
        raise ValueError("Wrong decoded sound duration or channels")
    power = float(np.sum(expected.astype(float) ** 2))
    scale = float(np.sum(expected.astype(float) * actual) / power) if power else 0
    bad = []
    for i in range(0, len(actual), 960):
        x = expected[i : i + 960].astype(float)
        y = actual[i : i + 960].astype(float)
        if np.linalg.norm(scale * x - y) > max(
            0.04 * np.linalg.norm(x), 0.0001 * np.sqrt(x.size)
        ):
            bad.append(i)
    return {
        "passed": bool(not bad and 0.90 <= scale <= 1.11),
        "gain": scale,
        "failed_blocks": len(bad),
        "first_bad_sample": bad[0] if bad else None,
    }


def critique(ledger, fps):
    """Direct listening to repeated gain changes, clustered details and missing layers."""
    ducks = sorted(e["frame"] for e in ledger if e["action"] == "duck")
    details = sorted(
        e["frame"]
        for e in ledger
        if e.get("role") in DETAILS and e.get("status") == "rendered"
    )
    rate = Fraction(fps)
    return {
        "dense_ducks": [
            t for i, t in enumerate(ducks) if i >= 2 and t - ducks[i - 2] <= 6 * rate
        ],
        "close_details": [
            t for i, t in enumerate(details) if i and t - details[i - 1] <= 3 * rate
        ],
        "suppressed": [e["frame"] for e in ledger if e.get("status") == "suppressed"],
    }


def delivery(report, path, output):
    """Repeat mix validation on delivered samples after the normal playback check."""
    from playback import audio

    n = sample(report["frames"], load(path)["plan"]["fps"])
    with av.open(str(output)) as c:
        if len(c.streams.audio) != 1:
            raise ValueError("Expected one stereo program")
        x = np.hstack(list(audio(c, 0, n)))
    result = check(report, path, x)
    if not result["passed"]:
        raise ValueError("Final sound differs from approved mix or lacks headroom")
    return result


def audibility(stems, fps):
    """Locate potential masking and fold-down loss for listening, never approval."""
    if not stems:
        return []
    shape = next(iter(stems.values())).shape
    if (
        len(shape) != 2
        or shape[1] != 2
        or any(x.shape != shape or not np.isfinite(x).all() for x in stems.values())
    ):
        raise ValueError("Use aligned finite stereo stems")
    hop = RATE // 5
    taper = np.hanning(hop)[:, None]
    bins = np.searchsorted(
        np.fft.rfftfreq(hop, 1 / RATE), [0, 80, 160, 315, 630, 1250, 2500, 5000, 10000]
    )

    def bands(block):
        spectrum = np.fft.rfft(block * taper[: len(block)], n=hop, axis=0)
        return np.add.reduceat((abs(spectrum) ** 2).sum(axis=1), bins)

    mix = sum(stems.values())
    events = []
    for role, x in stems.items():
        if role == "Music":
            continue
        # Preserve the role summary for older readers, plus every contiguous risk.
        incidents = []
        active = {}
        rate = Fraction(fps)

        def extend(kind, start, length, severity):
            current = active.get(kind)
            if current is None:
                current = dict(kind=kind, start=int(start * rate / RATE), blocks=0)
                active[kind] = current
                incidents.append(current)
            current["blocks"] += 1
            current["end"] = math.ceil((start + length) * rate / RATE)
            if severity > current.get("severity", -1):
                current.update(frame=int(start * rate / RATE), severity=float(severity))

        worst = None
        run = longest = 0
        mono = None
        for start in range(0, len(x), hop):
            a = x[start : start + hop]
            energy = np.mean(a * a)
            if energy < 1e-6:
                active.clear()
                run = 0
                continue
            loss = 10 * np.log10(max(1e-12, np.mean(a.mean(axis=1) ** 2) / energy))
            frame = int(start * Fraction(fps) / RATE)
            if mono is None or loss < mono[0]:
                mono = (float(loss), frame)
            target = bands(a)
            other = bands(mix[start : start + hop] - a)
            buried = float(
                target[other >= 10 * target].sum() / max(1e-12, target.sum())
            )
            for kind, severity, flagged in (
                ("mask", buried, buried >= 0.6),
                ("mono", -loss, loss < -9),
            ):
                if flagged:
                    extend(kind, start, len(a), severity)
                else:
                    active.pop(kind, None)
            run = run + 1 if buried >= 0.6 else 0
            if run > longest or worst is None or (run == longest and buried > worst[0]):
                longest = run
                worst = (buried, frame)
        if worst:
            events.append(
                dict(
                    role=role,
                    frame=worst[1],
                    risk=longest >= 2,
                    overlap=round(worst[0], 3),
                    consecutive=longest,
                    mono_frame=mono[1],
                    mono_db=round(mono[0], 2),
                    mono_risk=mono[0] < -9,
                    incidents=[
                        e for e in incidents if e["kind"] == "mono" or e["blocks"] >= 2
                    ],
                )
            )
    return events


def location_speech(path, fps):
    """Offline speech candidates on an isolated location stem, in proof frames."""
    if sys.platform != "darwin":
        return None
    try:
        result = subprocess.run(
            [
                "swift",
                Path(__file__).with_name("speech_events.swift"),
                Path(path).resolve(),
            ],
            capture_output=True,
            check=True,
            timeout=60,
        )
        rate = float(Fraction(fps))
        return [
            [round(a * rate), round(b * rate)] for a, b in json.loads(result.stdout)
        ]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, OverflowError):
        return None


def speech_review(stems, fps, *, voices=(), location=None):
    """Flag sustained speech-band competition. Listening determines clarity."""
    rate = Fraction(fps)
    size = RATE // 5
    result = dict(location_status="unmarked", incidents=[])
    sources = {}
    if "Dialogue" in stems:
        sources["Dialogue"] = [(0, len(stems["Dialogue"]))]
    if "Location" in stems:
        ranges = list(voices)
        if ranges:
            result["location_status"] = "marked"
        elif location is not None:
            detected = location_speech(location, fps)
            result["location_status"] = (
                "unavailable" if detected is None else "estimated"
            )
            ranges = detected or []
        sources["Location"] = [(sample(a, rate), sample(b, rate)) for a, b in ranges]
    if not any(sources.values()):
        return result
    mix = sum(stems.values())
    freq = np.fft.rfftfreq(size, 1 / RATE)
    band = (freq >= 300) & (freq < 4000)
    taper = np.hanning(size)[:, None]

    def power(x):
        spectrum = np.fft.rfft(x * taper, axis=0)
        return float(np.sum(abs(spectrum[band]) ** 2) / size**2)

    for role, ranges in sources.items():
        current = None
        for start in range(0, len(mix) - size + 1, size):
            stop = start + size
            if not any(a <= start + size // 2 < b for a, b in ranges):
                current = None
                continue
            target = stems[role][start:stop]
            voice = power(target)
            competing = power(mix[start:stop] - target)
            # An inverted stem already has its own mono-loss diagnostic.
            if (
                voice < 1e-6
                or competing < 1e-6
                or voice > 4 * competing
                or np.mean(target.mean(axis=1) ** 2) < 0.125 * np.mean(target**2)
            ):
                current = None
                continue
            margin = round(10 * math.log10(voice / competing), 2)
            frame = int(start * rate / RATE)
            if current is None:
                current = dict(
                    role=role, start=frame, frame=frame, margin_db=margin, blocks=0
                )
            current["blocks"] += 1
            current["end"] = math.ceil(stop * rate / RATE)
            if margin < current["margin_db"]:
                current.update(frame=frame, margin_db=margin)
            if current["blocks"] == 2:
                result["incidents"].append(current)
    return result


def check(report, path, audio):
    mix = validate(report, path)
    result = compare(mix, audio.T)
    data = load(path)
    stems = {role: read(Path(path).parent / (role + ".wav")) for role in data["tracks"]}
    result["audibility"] = audibility(stems, data["plan"]["fps"])
    result["speech"] = speech_review(
        stems,
        data["plan"]["fps"],
        voices=data["plan"]["voices"],
        location=Path(path).parent / "Location.wav",
    )
    result["listen"] = critique(data["ledger"], data["plan"]["fps"])
    result["manifest"] = digest(Path(path))
    result["meters"] = measure(audio, len(mix))
    result["passed"] = result["passed"] and result["meters"]["peak"] <= -1
    return result


def interchange(report, manifest, source, destination):
    """Copy a straight-cut, video-only FCPXML and attach one editable lane per role."""
    import xml.etree.ElementTree as ET
    from urllib.parse import unquote, urlparse

    path = Path(manifest).resolve()
    mix = validate(report, path)
    data = load(path)
    fps = Fraction(data["plan"]["fps"])
    root = ET.parse(source)
    res = root.find("resources")
    project = root.find("project")
    seq = project.find("sequence")
    spine = seq.find("spine")

    def sec(value):
        return Fraction(value.removesuffix("s"))

    def tc(t):
        return str(Fraction(t) / fps) + "s"

    if (
        len(root.findall(".//sequence")) != 1
        or sec(seq.get("duration")) * fps != report["frames"]
        or len(spine) != len(report["shots"])
    ):
        raise ValueError("Wrong sequence")
    resources = {a.get("id"): a for a in res}
    for clip, s in zip(spine, report["shots"], strict=True):
        a = resources[clip.get("ref")]
        uri = urlparse(a.find("media-rep").get("src"))
        if (
            clip.tag != "asset-clip"
            or clip.get("srcEnable") != "video"
            or uri.scheme != "file"
            or Path(unquote(uri.path)).resolve() != Path(s["path"]).resolve()
            or sec(clip.get("offset")) * fps != s["record"]
            or (sec(clip.get("start")) - sec(a.get("start"))) * fps != s["in"]
            or sec(clip.get("duration")) * fps != s["out"] - s["in"]
            or any(child.tag not in ("marker", "asset-clip") for child in clip)
        ):
            raise ValueError("Picture differs from approved straight cut")
    previous = root.findall(".//asset-clip/asset-clip")
    if previous:
        if (
            len(previous) != 1
            or previous[0] not in list(spine[0])
            or previous[0].get("audioRole") != "music"
            or "music" not in report
        ):
            raise ValueError("Separate prior audio first")
        original = resources[previous[0].get("ref")]
        if (
            Path(
                unquote(urlparse(original.find("media-rep").get("src")).path)
            ).resolve()
            != Path(report["spec"]["music"]["source"]["path"]).resolve()
        ):
            raise ValueError("Unexpected original music")
        spine[0].remove(previous[0])
    project.set("name", Path(destination).stem)
    for role, index in data["tracks"].items():
        key = "sound" + str(index)
        if key in resources:
            raise ValueError("Duplicate track resource")
        a = ET.SubElement(
            res,
            "asset",
            id=key,
            name=role,
            start="0s",
            duration=f"{len(mix)}/{RATE}s",
            hasAudio="1",
            audioSources="1",
            audioChannels="2",
            audioRate=str(RATE),
        )
        ET.SubElement(
            a,
            "media-rep",
            kind="original-media",
            src=(path.parent / (role + ".wav")).as_uri(),
        )
        clip = ET.SubElement(
            spine[0],
            "asset-clip",
            ref=key,
            name=role,
            lane=str(-index),
            offset=spine[0].get("start"),
            start="0s",
            duration=tc(report["frames"]),
            audioRole=role.lower(),
        )
        marks = [
            (e["frame"], e["reason"]) for e in data["ledger"] if e.get("role") == role
        ]
        if role == "Music":
            marks.extend((e["target"], e["role"]) for e in report["music"]["events"])
        for frame, label in sorted(marks):
            ET.SubElement(clip, "marker", start=tc(frame), duration=tc(1), value=label)
    with Path(destination).open("xb") as f:
        f.write(
            b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
            + ET.tostring(root.getroot())
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("story", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--plan", type=Path)
    cli.add_argument("--picture-xml", type=Path)
    cli.add_argument("--manifest", type=Path)
    args = cli.parse_args()
    r = load(args.story)
    if args.picture_xml or args.manifest:
        if not (args.picture_xml and args.manifest) or args.plan:
            cli.error("Use both --picture-xml and --manifest without --plan")
        interchange(r, args.manifest, args.picture_xml, args.output)
    elif args.plan:
        build(r, load(args.plan), args.output)
        validate(r, args.output / "sound.json")
    else:
        with args.output.open("x") as f:
            json.dump(survey(r), f, indent=2)
