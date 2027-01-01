"""Source cues and story economy. Ratings describe evidence, not viewer emotions."""

from pathlib import Path


def moments(samples):
    """Rank movement followed by a pause with faces on adjacent samples."""
    candidates = []
    for before, peak, after in zip(samples, samples[1:], samples[2:]):
        frame, faces, motion = peak
        if (
            faces
            and (before[1] or after[1])
            and motion >= before[2]
            and motion > after[2]
        ):
            candidates.append(
                {
                    "frame": frame,
                    "faces": faces,
                    "motion_drop": round(motion - after[2], 3),
                    "status": "inspect",
                }
            )
    return sorted(candidates, key=lambda c: -c["motion_drop"])[:3]


def discover(row, detector=None):
    """Inspect proof windows at about 5 Hz. Never infer identity or assign reaction."""
    from broll import stamp

    path = Path(row["path"])
    if (
        not row.get("checked")
        or stamp(path) != row["stamp"]
        or not 0 <= row["in"] < row["out"] <= row["frames"]
    ):
        raise ValueError("Refresh proof first")
    import av
    import numpy as np

    from visual_editor import rectangles

    images = []
    observations = []
    samples = []
    previous = None
    with av.open(str(path)) as media:
        video = media.streams.video[0]
        if (
            video.frames != row["frames"]
            or abs(float(video.average_rate) - row["fps"]) > 0.001
        ):
            raise ValueError("Changed source cadence or length")
        media.seek(int(row["in"] / row["fps"] / video.time_base), stream=video)
        step = max(1, round(row["fps"] / 5))
        target = row["in"]
        for f in media.decode(video=0):
            n = round(f.time * row["fps"])
            if n < target:
                continue
            if n != target:
                raise ValueError("Missing sample")
            image = f.to_ndarray(
                format="rgb24", width=480, height=round(480 * f.height / f.width)
            )
            images.append(image)
            if len(images) == 40:
                batch = (detector or rectangles)(images)
                if len(batch) != len(images):
                    raise ValueError("Incomplete detector output")
                observations.extend(batch)
                images.clear()
            gray = image[::4, ::4].mean(2)
            motion = (
                float(np.abs(gray - previous).mean()) if previous is not None else 0
            )
            samples.append((n, motion))
            previous = gray
            target += step
            if target >= row["out"]:
                break
        if target < row["out"]:
            raise ValueError("Short source")
    if images:
        observations.extend((detector or rectangles)(images))
    if len(observations) != len(samples) or any(item is None for item in observations):
        return {"status": "unavailable", "candidates": []}
    cues = []
    for kind in ("face", "hand"):
        points = [
            (n, len(item.get(kind, [])), motion)
            for (n, motion), item in zip(samples, observations)
        ]
        for cue in moments(points):
            cue[kind + "_count"] = cue.pop("faces")
            cues.append(cue)
    return {"status": "review", "candidates": cues}


def validate(rows, spec):
    if spec.get("treatment", "chronological") != "chronological":
        raise ValueError(
            "Economy plans backward from a final reveal. Omit flash-forward treatments."
        )
    endings = {s["id"] for s in rows if s["stage"] == "payoff"}
    for s in rows:
        a, b = s["protect"]
        if "information" in s and (
            not isinstance(s["information"], str) or not s["information"].strip()
        ):
            raise ValueError("Supply a specific information group")
        cue = s.get("moment")
        if cue is not None and (
            not isinstance(cue, dict)
            or type(cue.get("frame")) != int
            or not a <= cue["frame"] < b
            or not isinstance(cue.get("evidence"), str)
            or not cue["evidence"].strip()
        ):
            raise ValueError("Confirm the observed gesture in its protected range")
        if "reveals" in s and s["reveals"] not in endings:
            raise ValueError("Unknown reveal")
        if s["stage"] == "payoff":
            limit = s.get("finish_by", s["out"])
            lead = s.get("lead_frames", 0)
            if (
                type(limit) != int
                or not b <= limit <= s["out"]
                or type(lead) != int
                or lead < 0
            ):
                raise ValueError("Check ending handles")
            if (
                not isinstance(s.get("ending"), str)
                or not s["ending"].strip()
                or type(s.get("strength")) != int
                or not 1 <= s["strength"] <= 3
                or type(s.get("reveal")) != int
                or not a <= s["reveal"] < b
                or s["reveal"] - lead < s["in"]
            ):
                raise ValueError(
                    "Supply visible payoff evidence, strength 1–3 and protected reveal"
                )

            resolution = s.get("resolution")
            if resolution is not None and (
                not isinstance(resolution, dict)
                or type(resolution.get("frame")) != int
                or not s["reveal"] <= resolution["frame"] < b
                or not isinstance(resolution.get("evidence"), str)
                or not resolution["evidence"].strip()
            ):
                raise ValueError("Verify the resolution inside the protected ending")


def redundant(seq):
    """Identify repeated information even when the purpose text differs."""
    seen = {}
    hashes = []
    pairs = []
    for s in seq:
        key = " ".join((s.get("information") or s["purpose"]).casefold().split())
        match = seen.get(key)
        code = s.get("hash")
        if code and len(code) >= 8:
            match = match or next(
                (
                    uid
                    for uid, h in hashes
                    if len(h) == len(code)
                    and (int(h, 16) ^ int(code, 16)).bit_count() <= 4
                ),
                None,
            )
            hashes.append((s["id"], code))
        if match and not s.get("moment"):
            pairs.append([match, s["id"]])
        else:
            seen[key] = s["id"]
    return pairs


def evaluate(shots, rate):
    end = shots[-1]
    reveal = end["record"] + end["reveal"] - end["in"]
    change = next(
        s["record"] + s["protect"][0] - s["in"] for s in shots if s["stage"] == "change"
    )
    release = end["out"] - end["reveal"] - 1
    cues = [
        {
            "id": s["id"],
            "record": s["record"] + s["moment"]["frame"] - s["in"],
            "evidence": s["moment"]["evidence"],
        }
        for s in shots
        if s.get("moment")
    ]
    warnings = []
    if not cues:
        warnings.append("no confirmed human cue")
    if reveal - change < rate:
        warnings.append("short buildup")
    if release < rate * 0.5:
        warnings.append("little time after reveal")
    if end["strength"] == 1:
        warnings.append("weak ending evidence")
    repeats = redundant(shots)
    if repeats:
        warnings.append("repeated information")
    return {
        "change": change,
        "reveal": reveal,
        "release_frames": release,
        "ending": end["ending"],
        "resolution": end.get("resolution") or "unconfirmed",
        "human_cues": cues,
        "repetitions": repeats,
        "warnings": warnings,
    }


def rank(result, rate):
    arc = evaluate(result["shots"], rate)
    result["arc"] = arc
    result["score"] = round(
        result["score"]
        - 10 * len(arc["repetitions"])
        + 2 * len(arc["human_cues"])
        - 2 * len(arc["warnings"]),
        4,
    )


def compare(result, rows, frames, rate):
    """Change only one optional beat at a time and re-fit all surviving durations."""
    from story_cut import _candidate

    ids = {s["id"] for s in result["shots"]}
    base = [r for r in rows if r["id"] in ids]
    trials = {}
    for row in rows:
        if row["stage"] != "beat":
            continue
        keep = row["id"] in ids
        case = [r for r in base if r != row] if keep else base + [row]
        trial = None
        if (
            len({s["order"] for s in case}) == len(case)
            and abs(row["fps"] - rate) <= 0.001
        ):
            trial = _candidate(
                sorted(case, key=lambda s: s["order"]),
                "chronological",
                frames,
                rate,
                economy=True,
            )
        t = {"action": "remove" if keep else "restore", "feasible": bool(trial)}
        if trial:
            t.update(
                cuts=[[s["id"], s["in"], s["out"]] for s in trial["shots"]],
                score_delta=round(trial["score"] - result["score"], 4),
                arc=trial["arc"],
            )
        trials[row["id"]] = t
    return trials


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.rows.read_text())
    if not rows or len({r["id"] for r in rows}) != len(rows):
        parser.error("Supply checked moments with unique IDs")
    suggestions = {r["id"]: discover(r) for r in rows}
    with args.output.open("x") as out:
        json.dump(suggestions, out, indent=2)
