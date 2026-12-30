"""Local composition estimates and editorial decisions, independent of the observer."""

import numpy as np

ACTIONS = {
    "walking",
    "running",
    "cooking",
    "riding",
    "drinking",
    "eating",
    "pouring",
    "swimming",
    "playing",
    "dancing",
}
GENERIC = {
    "person",
    "people",
    "crowd",
    "face",
    "hand",
    "sky",
    "tree",
    "building",
    "outdoor",
    "indoor",
    "adult",
    "land",
    "structure",
    "action",
    "place",
    "detail",
    "human",
}
SCALE = {"wide": 0, "medium": 1, "detail": 2, "closeup": 2}


def framing(frames, face):
    """Largest face area, otherwise spatial spread of contrast. Detail is a proxy."""
    if face >= 0.09:
        return "closeup"
    if face >= 0.012:
        return "medium"
    if face > 0:
        return "wide"
    gray = np.median(frames[::2, ::3, ::3].astype("f").mean(3), axis=0)
    # Ignore solid letterboxing.
    for _ in range(2):
        valid = np.flatnonzero(gray.max(1) > 8)
        if len(valid) > 1 and valid[-1] - valid[0] >= len(gray) * 0.3:
            gray = gray[valid[0] : valid[-1] + 1]
        gray = gray.T
    if min(gray.shape, default=0) < 5:
        return "unknown"
    dy, dx = np.gradient(gray)
    mass = np.hypot(dx, dy)
    if mass.mean() < 1:
        return "unknown"
    mass = np.maximum(0, mass - np.median(mass) * 0.55)

    def extent(profile):
        cdf = profile.cumsum() / profile.sum()
        return np.diff(np.searchsorted(cdf, [0.12, 0.88]))[0] / len(profile)

    spread = (extent(mass.sum(0)) * extent(mass.sum(1))) ** 0.5
    if spread < 0.35:
        return "detail"
    return "medium" if spread < 0.59 else "wide"


def ground(row, labels):
    """Reject unsupported action claims even when the model knows the word."""
    context = (row["tags"] | labels) - ACTIONS
    subjects = labels - ACTIONS
    for action in labels & ACTIONS:
        if action in row["tags"]:
            subjects.add(action)
        elif action in {"cooking", "pouring", "eating", "drinking"}:
            if context & {"dish", "food", "drink", "meal", "cup", "kitchen", "bowl"}:
                subjects.add(action)
        elif (
            row.get("energy", 0) > 2
            and context
            & {
                "person",
                "crowd",
                "face",
                "human",
            }
            and (
                action in {"walking", "running", "playing", "dancing"}
                or (
                    action == "swimming"
                    and context & {"water", "ocean", "pool", "river"}
                )
                or (action == "riding" and context & {"motorcycle", "bicycle", "horse"})
            )
        ):
            subjects.add(action)
    return subjects


def motifs(s):
    return (s.get("visible") or s["tags"]) - GENERIC - ACTIONS


def connected(a, b):
    return bool(motifs(a) & motifs(b) or (a["groups"] & b["groups"]) - GENERIC)


def size_change(a, b):
    left, right = (SCALE.get(s.get("framing")) for s in (a, b))
    return 0 if left is None or right is None else right - left


def join(a, b):
    """Reward motivated coverage while penalizing repeated views."""
    if not a or not b:
        return 0
    delta = size_change(a, b)
    common = motifs(a) & motifs(b)
    if abs(a["finger"] - b["finger"]).mean() < 14:
        return -18
    if common:
        if "framing" not in a or "framing" not in b:
            return 0
        return 9 if delta else -8
    if connected(a, b):
        return 5 if delta else 1
    if "framing" in a and "framing" in b and a["groups"] == b["groups"] and not delta:
        return -5
    return 0


def progress(seq):
    """A setup needs a bridge and a changed final image to earn a payoff."""
    first, last = seq[0], seq[-1]
    if last["obscured"] or last["cue"] == "unfinished gesture":
        return -8
    middle = seq[1:-1]
    score = 0
    if first.get("framing") == "wide" and "place" in first["groups"]:
        score += 2
    bridges = [m for m in middle if connected(first, m) and connected(m, last)]
    if bridges:
        score += 4
        if any(size_change(first, m) or size_change(m, last) for m in bridges):
            score += 3
        if (
            "food" in last["groups"]
            and last["tags"] & {"dish", "meal", "food", "drink", "dessert"}
            and any(m["tags"] & {"pouring", "cooking", "preparation"} for m in bridges)
        ):
            score += 5
    elif connected(first, last) and not any(
        connected(first, m) or connected(m, last) for m in middle
    ):
        score -= 5
    if connected(seq[-2], last):
        if size_change(seq[-2], last) < 0 and "place" in last["groups"]:
            score += 4
        if "people" in last["groups"] and "people" not in seq[-2]["groups"]:
            score += 3
    if (
        motifs(first) & motifs(last)
        and size_change(first, last)
        and any(not motifs(first) & motifs(m) for m in middle)
    ):
        score += 4
    if all("framing" in s for s in seq) and len({s["framing"] for s in seq}) == 1:
        score -= 3
    if len(seq) > 3 and any(
        not connected(a, b) and not connected(b, c)
        for a, b, c in zip(seq, seq[1:], seq[2:])
    ):
        score -= 4
    return score
