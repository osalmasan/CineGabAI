"""Local action evidence and explicit, bounded pairwise preferences."""

import itertools
import json

import numpy as np

import motion_critique as mc

ACTIONS = {
    "walking",
    "running",
    "riding",
    "swimming",
    "eating",
    "drinking",
    "cooking",
    "pouring",
}
GENERIC = ACTIONS | {"person", "face", "hand", "sky", "crowd"}
KEYS = ("continuity", "progression", "response", "return")


def measure(gray, times, visible, cue):
    shifts, valid = mc.flow(gray)
    unknown = {"action": "unknown", "phase": "unknown", "peak": None, "response": False}
    if valid.sum() < 14:
        return unknown
    change = mc.local_change(gray, shifts, valid)
    energy = change.reshape(4, 4).mean(1)
    if energy.max() < 0.008:
        return dict(unknown, phase="hold")
    i = int(change.argmax())
    phase = "sustained"
    if energy[-1] < 0.55 * energy.max() and valid[-4:].all():
        phase = "release"
    elif energy[0] < 0.55 * energy.max() and valid[:4].all():
        phase = "building"
    human = bool(visible & {"person", "hand", "face"}) or cue in (
        "gesture settles",
        "face pause",
    )
    action = next(
        iter(sorted(visible & ACTIONS)), "gesture" if cue else "local movement"
    )
    peak = (
        round(float(times[i] + times[i + 1]) / 2, 5) if phase != "sustained" else None
    )
    return {
        "action": action,
        "phase": phase,
        "peak": peak,
        "response": bool(human and phase == "release"),
    }


def attach(rows, sources):
    import visual_learning as visual

    for row in rows:
        t = row["seconds"]
        times = np.linspace(max(row["lo"], t - 0.6), min(row["hi"] - 0.04, t + 0.6), 17)
        frames = visual.window(sources[row["id"]], row, times)
        gray = frames[:, ::6, ::6].mean(3).astype("f")
        row["temporal"] = measure(
            gray, times, set(row.get("visible", row.get("tags", ()))), row.get("cue")
        )
        if row.get("obscured") or times[-1] - times[0] < 0.55:
            row["temporal"] = {
                "action": "unknown",
                "phase": "unknown",
                "peak": None,
                "response": False,
            }
        row["temporal"]["motifs"] = (
            sorted(set(row.get("visible", row.get("tags", ()))) - GENERIC)
            if row["temporal"]["phase"] != "unknown"
            else []
        )


def signature(seq):
    beats = [s.get("temporal", {}) for s in seq]
    motifs = [
        set(b.get("motifs", s.get("visible", ()))) - GENERIC for s, b in zip(seq, beats)
    ]
    n = max(1, len(seq) - 1)
    links = [bool(a & b) for a, b in itertools.pairwise(motifs)]
    progress = sum(
        x.get("phase") in ("building", "sustained")
        and y.get("phase") in ("release", "hold")
        and (link or y.get("response", False))
        for x, y, link in zip(beats, beats[1:], links)
    )
    return dict(
        continuity=sum(links) / n,
        progression=progress / n,
        response=float(any(b.get("response") for b in beats[1:])),
        **{
            "return": float(
                len(seq) > 2 and bool((motifs[0] & motifs[-1]) - motifs[-2])
            )
        },
    )


def learn(path):
    weights = dict.fromkeys(KEYS, 0.0)
    if path is None:
        return weights
    error = "Expected a small JSON list of blind pairs with a, b and winner"
    with path.open("rb") as f:
        data = f.read(1048577)
    if len(data) > 1048576:
        raise ValueError(error)
    pairs = json.loads(data)
    if not isinstance(pairs, list):
        raise ValueError(error)  # noqa: TRY004 - invalid JSON value
    count = 0
    for p in pairs:
        if (
            not isinstance(p, dict)
            or set(p) != {"a", "b", "winner"}
            or p["winner"] not in ("a", "b", "tie")
        ):
            raise ValueError(error)
        for x in (p["a"], p["b"]):
            if (
                not isinstance(x, dict)
                or set(x) != set(KEYS)
                or any(
                    type(v) not in (float, int) or not 0 <= v <= 1 for v in x.values()
                )
            ):
                raise ValueError(error)
        if p["winner"] == "tie":
            continue
        count += 1
        for k in KEYS:
            weights[k] += (p["a"][k] - p["b"][k]) * (1 if p["winner"] == "a" else -1)
    return {
        k: round(max(-0.5, min(0.5, 3 * v / (count + 4))), 4)
        for k, v in weights.items()
    }


def score(seq, emotion, weights):
    values = signature(seq)
    focus = {"warmth": "response", "wonder": "progression", "nostalgia": "return"}.get(
        emotion
    )
    return sum(
        (9 if k == focus else 5) * (1 + weights[k]) * v for k, v in values.items()
    )


def bounds(shot, n, low, high):
    peak = shot.get("temporal", {}).get("peak")
    if peak is None:
        return low, high
    a = max(low, peak + 0.16 - (n - 1) / 30)
    b = min(high, peak - 0.16)
    return (a, b) if a <= b else (low, high)
