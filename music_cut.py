"""Private, sample-based music spotting for approved story ranges."""

import hashlib
import itertools
import wave
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

MODES = ("location", "music-led", "locked", "original")
ROLES = {
    "beat",
    "downbeat",
    "phrase",
    "build",
    "drop",
    "break",
    "rest",
    "vocal",
    "energy",
    "return",
    "subdivision",
    "pickup",
    "onset",
}


def source(path):
    path = Path(path).expanduser().resolve()
    with wave.open(str(path)) as w, path.open("rb") as f:
        return {
            "path": str(path),
            "rate": w.getframerate(),
            "samples": w.getnframes(),
            "sha256": hashlib.file_digest(f, "sha256").hexdigest(),
        }


def frame(samples, rate, fps):
    return round(samples * Fraction(str(fps)) / rate)


def markers(sheet, report, origin):
    src = sheet["source"]
    fps = Fraction(sheet["fps"])
    rate = src["rate"]
    if (
        type(origin) != int
        or origin < 0
        or origin + round(report["frames"] * rate / fps) > src["samples"]
    ):
        raise ValueError("Recording does not cover the edit")
    shots = {s["id"]: s for s in report["shots"]}
    result = []
    for c in sheet["cues"]:
        if (
            not isinstance(c, dict)
            or {"target", "frame", "until", "actual", "error", "missed"}.intersection(c)
            or type(c.get("sample")) != int
            or c.get("role") not in ROLES
            or type(c.get("confirmed")) != bool
            or type(c.get("confidence")) not in (int, float)
            or not 0 <= c["confidence"] <= 1
        ):
            raise ValueError("Check cue evidence")
        t = frame(c["sample"] - origin, rate, fps)
        if not 0 <= t < report["frames"] or c["sample"] < origin:
            raise ValueError("Cue outside edit")
        m = dict(c, frame=t)
        if c["role"] == "vocal" and "end" not in c:
            raise ValueError("Vocal windows require an end sample")
        if "end" in c:
            if type(c["end"]) != int or not c["sample"] < c["end"] <= src["samples"]:
                raise ValueError("Invalid cue window")
            m["until"] = frame(c["end"] - origin, rate, fps)
        if "shot" in c or "event" in c:
            s = shots.get(c.get("shot"))
            e = c.get("event")
            if (
                not s
                or (e == "cut" and not s["record"])
                or not c["confirmed"]
                or c["role"] == "onset"
                or type(c.get("offset")) != int
                or type(c.get("tolerance")) != int
                or c["tolerance"] < 0
                or not 0 <= t + c["offset"] < report["frames"]
                or (
                    e != "cut"
                    and not (type(e) == int and s["protect"][0] <= e < s["protect"][1])
                )
            ):
                raise ValueError(
                    "Use confirmed cues and a cut or protected source frame"
                )
            m["target"] = t + c["offset"]
        result.append(m)
    return sorted(result, key=lambda m: m["frame"])


def events(shots, marks):
    index = {s["id"]: s for s in shots}
    out = []
    for m in marks:
        if "target" not in m:
            continue
        s = index[m["shot"]]
        actual = s["record"]
        if m["event"] != "cut":
            actual += m["event"] - s["in"]
        error = actual - m["target"]
        out.append(
            dict(m, actual=actual, error=error, missed=abs(error) > m["tolerance"])
        )
    return out


def safe(shots, bounds):
    for i, s in enumerate(shots):
        row = bounds[s["id"]]
        a, b = s["protect"]
        if not row["in"] <= s["in"] <= a < b <= s["out"] <= row["out"]:
            return False
        if s.get("finish_by") is not None and s["out"] > s["finish_by"]:
            return False
        for other in shots[:i]:
            if other["path"] == s["path"] and max(s["in"], other["in"]) < min(
                s["out"], other["out"]
            ):
                return False
    return True


def adjust(report, marks, strategy):
    """Move a join without moving other actions, then slip protected events."""
    shots = deepcopy(report["shots"])
    bounds = {s["id"]: s for s in report["rows"]}
    ticks = [
        m["frame"]
        for m in marks
        if m["confirmed"] and m["role"] in ("beat", "downbeat", "drop", "return")
    ]
    if strategy == "beat" and not ticks:
        raise ValueError("Beat comparison needs confirmed beats")
    for i in range(1, len(shots)):
        a, b = shots[i - 1 : i + 1]
        targets = (
            ticks
            if strategy == "beat"
            else [
                m["target"]
                for m in marks
                if m.get("shot") == b["id"] and m["event"] == "cut"
            ]
        )
        if not targets:
            continue
        delta = min(targets, key=lambda f: abs(f - b["record"])) - b["record"]
        left = dict(a, out=a["out"] + delta)
        right = dict(b, record=b["record"] + delta, **{"in": b["in"] + delta})
        trial = shots[: i - 1] + [left, right] + shots[i + 1 :]
        if safe(trial, bounds):
            shots = trial
    if strategy == "phrase":
        for i, s in enumerate(shots):
            requests = [
                e
                for e in events(shots, marks)
                if e["shot"] == s["id"] and e["event"] != "cut"
            ]
            if not requests:
                continue
            # Median minimizes total absolute error. Prefer the existing shot on ties.
            deltas = [0] + [e["error"] for e in requests]
            for d in sorted(
                deltas, key=lambda v: sum(abs(e["error"] - v) for e in requests)
            ):
                trial = shots.copy()
                trial[i] = dict(s, out=s["out"] + d, **{"in": s["in"] + d})
                if safe(trial, bounds):
                    shots = trial
                    break
    return shots


def apply(report):
    sheet = report["spec"]["music"]
    if (
        not isinstance(sheet, dict)
        or not isinstance(sheet.get("cues"), list)
        or "origin" not in sheet
    ):
        raise ValueError("Supply the cue list and recording origin")
    try:
        fps = Fraction(sheet.get("fps", ""))
    except (ValueError, ZeroDivisionError, TypeError) as exc:
        raise ValueError("Expected exact frame rate") from exc
    mode = sheet.get("mode")
    if (
        sheet.get("version") != 1
        or mode not in MODES[1:]
        or sheet.get("revision") != report["spec"]["revision"]
        or not isinstance(sheet.get("rights"), str)
        or not sheet["rights"].strip()
        or fps <= 0
        or abs(float(fps) - report["fps"]) > 0.0001
        or not isinstance(sheet.get("source"), dict)
        or not sheet["source"].get("path")
        or sheet["source"] != source(sheet["source"]["path"])
    ):
        raise ValueError("Check mode, recording, permission, cadence and revision")
    strategy = sheet.get("strategy", "phrase" if mode == "music-led" else "hold")
    options = ["hold", "phrase"] if mode == "music-led" else ["hold"]
    initial = markers(sheet, report, sheet["origin"])
    if not any("target" in m for m in initial):
        raise ValueError("Confirm at least one musical event")
    if mode == "music-led" and any(
        m["confirmed"] and m["role"] in ("beat", "downbeat", "drop", "return")
        for m in initial
    ):
        options.append("beat")
    if strategy not in options:
        raise ValueError("Timing strategy incompatible with mode or markers")
    trials = []
    for kind in options:
        shots = report["shots"] if kind == "hold" else adjust(report, initial, kind)
        trials.append(
            {
                "strategy": kind,
                "origin": sheet["origin"],
                "events": events(shots, initial),
                "starts": [s["record"] for s in shots],
            }
        )
        if kind == strategy:
            selected = shots
    for slip in sheet.get("slips", []):
        if mode != "locked" or type(slip) != int:
            raise ValueError(
                "Only locked picture can audition authorized recording slips"
            )
        origin = sheet["origin"] + round(slip * sheet["source"]["rate"] / fps)
        marks = markers(sheet, report, origin)
        trials.append(
            {"strategy": "hold", "origin": origin, "events": events(selected, marks)}
        )
    winner = min(
        (t for t in trials if t["strategy"] == strategy),
        key=lambda t: sum(abs(e["error"]) for e in t["events"]),
    )
    report["shots"] = selected
    report["joins"] = deepcopy(report["joins"])
    for j, s in zip(report["joins"], selected[1:]):
        j["frame"] = s["record"]
        j["story_options"] = j.pop("options")
    if "arc" in report:
        from payoff import evaluate

        report["arc"] = evaluate(selected, report["fps"])
    report["music"] = {
        "selected": winner["strategy"],
        "origin": winner["origin"],
        "markers": markers(sheet, report, winner["origin"]),
        "events": winner["events"],
        "trials": trials,
        "holds": [e["shot"] for e in winner["events"] if e["missed"]],
    }
    if "voices" in sheet:
        overlaps = []
        for a, b in sheet["voices"]:
            if type(a) != int or type(b) != int or not 0 <= a < b <= report["frames"]:
                raise ValueError("Protect voice windows on the record clock")
            for cue in report["music"]["markers"]:
                if cue["role"] == "vocal":
                    start = max(a, cue["frame"])
                    end = min(b, cue["until"])
                    if start < end:
                        overlaps.append([start, end])
        report["music"]["voice_conflicts"] = overlaps
    return report


def tempo(samples, rate):
    """Local BPM between consecutive user-confirmed beats, including tempo changes."""
    if len(samples) < 3 or any(a >= b for a, b in itertools.pairwise(samples)):
        raise ValueError("Mark at least three successive beats")
    return [round(60 * rate / (b - a), 3) for a, b in itertools.pairwise(samples)]


def suggest(audio, rate):
    """10 ms spectral flux candidates. Never promote a transient to a musical beat."""
    import numpy as np

    hop = round(rate / 100)
    mono = np.asarray(audio, dtype=float).mean(axis=0)
    if len(mono) < 4 * hop:
        return []
    blocks = np.lib.stride_tricks.sliding_window_view(mono, hop * 2)[::hop]
    mag = np.abs(np.fft.rfft(blocks * np.hanning(hop * 2)))
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    threshold = max(1e-6, np.percentile(flux, 90))
    return [
        {
            "sample": (i + 2) * hop,
            "role": "onset",
            "confirmed": False,
            "confidence": round(float(v / flux.max()), 3),
        }
        for i, v in enumerate(flux)
        if v > threshold and v == max(flux[max(0, i - 4) : i + 5])
    ]


def sync(reference, proof, rate):
    """Compare the authorized music stem to each decoded second at zero lag."""
    import numpy as np

    if reference.shape != proof.shape:
        raise ValueError("Stem and proof duration differ")
    scores = []
    for i in range(0, proof.shape[1], rate):
        x = reference[:, i : i + rate].astype(float)
        y = proof[:, i : i + rate].astype(float)
        if np.mean(x * x) < 1e-9:
            continue
        norm = np.sqrt(np.sum(x * x) * np.sum(y * y))
        scores.append((i // rate, round(float(np.sum(x * y) / norm), 5) if norm else 0))
    return {
        "passed": bool(scores) and min(v for _, v in scores) >= 0.5,
        "correlations": scores,
    }


def rhythm(cuts, beats, frames):
    """Listening prompts only. A deliberate repeated pattern can work."""
    edges = [0, *cuts, frames]
    lengths = [b - a for a, b in itertools.pairwise(edges)]
    aligned = sum(any(abs(c - b) <= 1 for b in beats) for c in cuts)
    return {
        "lengths": lengths,
        "aligned": aligned,
        "mechanical_risk": len(cuts) >= 4
        and aligned >= 0.8 * len(cuts)
        and max(lengths) - min(lengths) <= 2,
    }


def assess(report, cuts, hits, observations=None, *, handoffs=None):
    """Compare independent observations with planned offsets. Missing evidence stays open."""
    music = report["music"]
    marks = music["markers"]
    beats = [
        m["frame"]
        for m in marks
        if m["confirmed"]
        and m["role"] in ("beat", "downbeat", "drop", "return", "subdivision")
    ]
    actual = []
    unresolved = []
    missed = []
    for e in music["events"]:
        expected = e["actual"]
        if e["event"] == "cut":
            matches = [c for c in cuts if abs(c - expected) <= 6]
            seen = (handoffs or {}).get(str(expected), matches[0] if len(matches) == 1 else None)
        else:
            seen = (observations or {}).get(expected)
        if seen is None:
            unresolved.append(expected)
            continue
        error = seen - e["target"]
        actual.append(
            {"shot": e["shot"], "observed": seen, "error": error, "target": e["target"]}
        )
        if abs(error) > e["tolerance"]:
            missed.append(expected)
    return {
        "events": actual,
        "missed": missed,
        "unresolved": unresolved,
        "rhythm": rhythm(cuts, beats, report["frames"]),
        "voice_conflicts": music.get("voice_conflicts", []),
        "unconfirmed_hits": [h for h in hits if all(abs(b - h) > 2 for b in beats)],
    }


def excerpt(sheet, origin, frames):
    """Return just the selected source range on the review clock."""
    import av
    import numpy as np

    from playback import RATE

    fps = Fraction(sheet["fps"])
    start = round(Fraction(origin * RATE, sheet["source"]["rate"]))
    n = round(frames * RATE / fps)
    convert = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
    blocks = []
    cursor = 0
    with av.open(sheet["source"]["path"]) as c:
        for f in c.decode(audio=0):
            for block in convert.resample(f):
                if cursor + block.samples > start:
                    blocks.append(block.to_ndarray()[:, max(0, start - cursor) :])
                cursor += block.samples
            if cursor >= start + n:
                break
        for block in convert.resample(None):
            blocks.append(block.to_ndarray())
    return np.hstack(blocks)[:, :n]


def graded_event(ref, candidates):
    """Match texture across a grade. Require a unique high-correlation frame."""
    import numpy as np

    def unit(image):
        centered = image.astype(float) - image.mean()
        return centered / np.linalg.norm(centered) if centered.std() >= 6 else None

    target = unit(ref)
    if target is None:
        return None
    scores = sorted(
        (float(np.sum(target * other)), frame)
        for frame, image in candidates
        if (other := unit(image)) is not None
    )
    if len(scores) >= 2 and scores[-1][0] >= .99 and scores[-1][0] - scores[-2][0] > .0005:
        return scores[-1][1]
    return None


def observe(report, images):
    """Compare protected events against nearby decoded source frames, excluding ties."""
    import av
    import numpy as np

    observations = {}
    for e in report["music"]["events"]:
        if e["event"] == "cut":
            continue
        shot = next(s for s in report["shots"] if s["id"] == e["shot"])
        with av.open(shot["path"]) as c:
            st = c.streams.video[0]
            st.cctx.thread_count = 3
            start = st.start_time or 0
            c.seek(start + int(e["event"] / st.average_rate / st.time_base), stream=st)
            for f in c.decode(st):
                i = round((f.pts - start) * st.time_base * st.average_rate)
                if i < e["event"]:
                    continue
                if i == e["event"]:
                    ref = (
                        f.reformat(width=96, height=54, format="gray")
                        .to_ndarray()
                        .astype(float)
                    )
                    t = e["actual"]
                    scores = sorted(
                        (np.abs(ref - images[j]).mean(), j)
                        for j in range(max(t - 6, 0), min(t + 7, len(images)))
                    )
                    if scores[0][0] < 10 and scores[0][0] + 0.05 < scores[1][0]:
                        observations[t] = scores[0][1]
                    elif scores[0][0] >= 10:
                        found = graded_event(ref, [(j, images[j]) for _, j in scores])
                        if found is not None:
                            observations[t] = found
                break
    return observations


def review(report, scan, images, audio, *, handoffs=None):
    from playback import RATE
    from story_cut import picture, verify

    verify(report, picture(report))
    sheet = report["spec"]["music"]
    if (
        Fraction(scan["fps"]) != Fraction(sheet["fps"])
        or scan["frames"] != report["frames"]
    ):
        raise ValueError("Wrong music proof clock")
    result = assess(report, scan["cuts"], scan["hits"], observe(report, images), handoffs=handoffs)
    stem = excerpt(sheet, report["music"]["origin"], report["frames"])
    result["sync"] = sync(stem, audio, RATE)
    result["passed"] = (
        result["sync"]["passed"] and not result["missed"] and not result["unresolved"]
    )
    return result


def draft(path, fps, frames, origin, mode, revision, rights):
    """Start a private cue sheet with absolute sample positions and unconfirmed hits."""
    src = source(path)
    if (
        mode not in MODES[1:]
        or not rights.strip()
        or revision < 0
        or origin < 0
        or frames < 1
        or not 1 <= Fraction(fps) <= 120
        or origin + round(frames * src["rate"] / Fraction(fps)) > src["samples"]
    ):
        raise ValueError("Check brief, selected recording and duration")
    sheet = {
        "version": 1,
        "mode": mode,
        "fps": fps,
        "revision": revision,
        "rights": rights,
        "origin": origin,
        "source": src,
        "cues": [],
    }
    from playback import RATE

    x = excerpt(sheet, origin, frames)
    for hit in suggest(x, RATE):
        pos = round(Fraction(hit["sample"] * src["rate"], RATE))
        if frame(pos, src["rate"], fps) < frames:
            sheet["cues"].append(dict(hit, sample=pos + origin))
    return sheet


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", choices=MODES[1:], required=True)
    parser.add_argument("--fps", required=True)
    parser.add_argument("--frames", type=int, required=True)
    parser.add_argument("--origin", type=int, default=0, help="First source sample")
    parser.add_argument("--revision", type=int, default=0)
    parser.add_argument("--rights", required=True)
    args = parser.parse_args()
    result = draft(
        args.recording,
        args.fps,
        args.frames,
        args.origin,
        args.mode,
        args.revision,
        args.rights,
    )
    if any((p / ".git").exists() for p in args.output.resolve().parents):
        parser.error("Keep cue sheets outside Git")
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
