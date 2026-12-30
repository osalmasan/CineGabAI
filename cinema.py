"""Evidence-backed short scene concepts and synchronized location sound."""

import itertools
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

import story_first
import temporal_direction as td

CRITERIA = (
    "emotional impact",
    "visual harmony",
    "narrative coherence",
    "rhythm and musicality",
    "motivated transitions",
    "originality",
    "professional finish",
)
CONCEPTS = {
    "diary": "Enter a place, meet a person and return to a familiar detail",
    "rhythm": "Build through linked motion and land on a quieter beat",
    "observation": "Open on a detail and reveal the wider setting",
}


def profile(path):
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get("approved") is not True:
        raise ValueError("Explicit approval of the reference standard is required")
    styles = data.get("standards")
    if (
        not isinstance(styles, list)
        or not styles
        or not all(isinstance(x, str) and x in CONCEPTS for x in styles)
        or len(set(styles)) != len(styles)
    ):
        raise ValueError("Choose distinct diary, rhythm or observation standards")
    return styles


def screen(rows, rejected):
    keep = []
    for s in rows:
        reason = None
        if s["obscured"]:
            reason = "obstruction"
        elif not 10 < s["light"] < 245:
            reason = "exposure"
        elif s["detail"] < 1.5:
            reason = "low detail"
        elif s["cap"] < 25:
            reason = "short handles"
        if reason:
            rejected.append([s["name"], s["seconds"], reason])
        else:
            keep.append(s)
    return keep


def motive(a, b, reason):
    if reason == "similar view":
        return None
    link, strength = story_first.link(a, b)
    if strength >= 4:
        return "connect " + link
    if reason not in ("contrast", "shared setting"):
        return reason
    if link:
        return link
    if abs(a["energy"] - b["energy"]) >= 8:
        return "accelerate" if a["energy"] < b["energy"] else "release motion"
    if reason == "shared setting" and a["groups"] != b["groups"]:
        return "shift viewpoint on " + min(a["groups"] & b["groups"])
    return None


def concept_scores(seq):
    first, last = seq[0], seq[-1]
    people = any("people" in s["groups"] or s["face"] for s in seq)
    echo = bool(story_first.subjects(first) & story_first.subjects(last))
    rise = any(a["energy"] + 2 < b["energy"] for a, b in itertools.pairwise(seq))
    release = max(s["energy"] for s in seq[:-1]) > last["energy"] + 2
    return {
        "diary": 4 * ("place" in first["groups"])
        + 6 * people
        + 5 * echo
        + 3 * bool(last["cue"]),
        "rhythm": 6 * rise + 6 * release + 4 * any(s["cue"] for s in seq),
        "observation": 7 * ("detail" in first["groups"])
        + 6 * ("place" in last["groups"])
        + 3 * (last["energy"] < 4),
    }


def shortlist(choices, standards, weights):
    """Select distinct orders for three competing briefs before the first encode."""
    options = []
    for merit, seq, roles, links, lengths in choices:
        reasons = [motive(a, b, link[0]) for a, b, link in zip(seq, seq[1:], links)]
        if not all(reasons):
            continue
        justified = [(r, l[1]) for r, l in zip(reasons, links, strict=True)]
        scores = concept_scores(seq)
        borders = [np.mean(s["finger"] < 5) > 0.4 for s in seq]
        penalty = 12 * sum(x != y for x, y in itertools.pairwise(borders))
        preference = sum(v * weights[k] for k, v in td.signature(seq).items())
        base = (
            merit
            - penalty
            + 6 * preference
            + sum(scores[k] for k in standards) / len(standards)
        )
        options.append((base, scores, (seq, roles, justified, lengths)))
    selected = []
    ideas = []
    used = set()
    for name in dict.fromkeys([*standards, *CONCEPTS]):
        ranked = sorted(options, key=lambda opt: opt[0] + opt[1][name], reverse=True)
        for base, scores, choice in ranked:
            key = tuple(s["id"] for s in choice[0])
            if key in used:
                continue
            used.add(key)
            ideas.append(
                {
                    "concept": name,
                    "aim": CONCEPTS[name],
                    "order": [s["name"] for s in choice[0]],
                }
            )
            selected.append((base + scores[name], *choice))
            break
    return sorted(selected, key=lambda c: -c[0]), ideas


def mix(result, folder):
    pieces = []
    for s, n in zip(result["shots"], result["frames"], strict=True):
        path = folder / (Path(s["name"]).stem + ".wav")
        with wave.open(str(path), "rb") as f:
            if f.getparams()[:3] != (2, 2, 48000):
                raise ValueError("Need stereo 48 kHz PCM16 WAV")
            count = n * 1600
            start = round(s["start"] * 48000)
            if start < 0 or start + count > f.getnframes():
                raise ValueError("Short location recording")
            f.setpos(start)
            x = (
                np.frombuffer(f.readframes(count), dtype="<i2")
                .reshape(count, 2)
                .T.astype("f")
                / 32768
            )
        # Taper boundaries without moving dialogue or changing the duration.
        ramp = np.linspace(0, 1, min(576, count // 2))
        x[:, : len(ramp)] *= ramp
        x[:, -len(ramp) :] *= ramp[::-1]
        pieces.append(x)
    return np.hstack(pieces)


def soundtrack(folder, result, audio):
    import av_critic

    x = mix(result, audio)
    level = av_critic.measure(x, x.shape[1])
    gain = min(-18 - level["lufs"], -2 - level["peak"], 15)
    x *= 10 ** (gain / 20)
    dest = folder / "review.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-n",
            "-v",
            "error",
            "-i",
            str(folder / "scene.mp4"),
            "-f",
            "f32le",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-i",
            "pipe:0",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(dest),
        ],
        input=x.T.astype("<f4").tobytes(),
        check=True,
    )
    report = av_critic.inspect(dest)
    if report["frames"] != sum(result["frames"]):
        raise ValueError("Wrong frame count")
    result["av"] = {
        k: report[k]
        for k in ("frames", "samples", "sound", "quiet", "still", "accented", "sha256")
    }
    result["av"]["criteria"] = CRITERIA
