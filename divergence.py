"""Choose contrasting screen orders from the same locally assessed candidates."""

from itertools import pairwise

RHYTHM = {
    "wonder": [38, 36, 30, 40],
    "warmth": [32, 36, 36, 40],
    "nostalgia": [40, 32, 32, 40],
    "counterpoint": [30, 40, 36, 38],
}
PLACE = {"nature", "place", "city", "water"}
CLOSE = {"detail", "people", "food", "action"}


def motive(groups, emotion):
    a, b, c, d = groups
    echo = (a & d) - {"people", "action", "place", "detail"}
    reveal = bool(d & PLACE and (a | c) & CLOSE and d != c)
    human = bool("people" in d and (b | c) & {"food", "detail", "action", "people"})
    if emotion == "wonder":
        score = (
            20 * reveal
            + 9 * bool(a & CLOSE)
            + 6 * bool((b | c) & {"action", "transit"})
        )
        idea = "hold the wider reveal" if reveal else "open with a clue"
    elif emotion == "warmth":
        score = (
            20 * human
            + 7 * bool(a & PLACE)
            + 8 * bool(c & {"detail", "food", "action"})
        )
        idea = "linger on people" if human else "move closer to a shared detail"
    elif emotion == "nostalgia":
        score = 20 * bool(echo) + 8 * bool((b | c) & CLOSE) + 6 * bool(d - a)
        idea = "return to " + min(echo) if echo else "hold a familiar detail"
    else:
        score = 16 * bool(a & CLOSE and b & PLACE) + 10 * bool(echo) + 7 * bool(c - d)
        idea = (
            "show the detail before its setting"
            if a & CLOSE and b & PLACE
            else "contrast the final pair"
        )
    if not all(groups):
        score -= 10
    if c == d:
        score -= 10
    return score, idea


def select(base, rows, labels, emotion):
    """Limit disruption to the original edit and avoid cloning an existing option."""

    def ids(r):
        return tuple(s["id"] for s in r[1])

    def risk(r):
        return sum(ch["penalty"] for ch in r[4])

    def differs(a, b):
        return (
            sum(x != y for x, y in zip(a, b)) >= 2
            and len(set(pairwise(a)) & set(pairwise(b))) <= 1
        )

    def unsafe(row):
        return any(
            "gesture" in flag or "reversal" in flag
            for check in row[4]
            for flag in check["flags"]
        )

    chosen = []
    used = [ids(base)]
    candidates = []
    for row in rows:
        if row[0] > base[0] + 48 or risk(row) > risk(base) + 18 or unsafe(row):
            continue
        groups = [labels(s) for s in row[1]]
        if len({frozenset(g) for g in groups if g}) < 2:
            continue
        candidates.append((row, ids(row), groups))
    for mode in [emotion, "counterpoint"]:
        best = None
        for row, order, groups in candidates:
            if not all(differs(order, seen) for seen in used):
                continue
            strength, idea = motive(groups, mode)
            if strength < 12:
                continue
            # Prefer a new ending and a specific connection over arbitrary novelty.
            different = sum(order[-1] != seen[-1] for seen in used)
            score = strength + 6 * different - 0.62 * (row[0] - base[0])
            if score > 0 and (best is None or score > best[0]):
                best = score, row, order, idea
        if best is None:
            break
        _, row, order, idea = best
        chosen.append((row, mode, idea))
        used.append(order)
    return chosen
