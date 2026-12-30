"""Compare evidence for a story before choosing any cut points."""

from collections import Counter
from itertools import pairwise

# A recurring generic class is too weak to establish the same subject.
GENERIC = {
    "people",
    "person",
    "human",
    "adult",
    "group",
    "face",
    "man",
    "woman",
    "child",
    "outdoor",
    "indoors",
    "outdoors",
    "indoor",
    "sky",
    "land",
    "natural",
    "scenery",
    "scene",
    "structure",
    "building",
    "architecture",
    "object",
    "travel",
    "transportation",
    "action",
    "detail",
    "place",
    "clothing",
    "footwear",
    "animal",
    "plant",
    "water",
    "vehicle",
    "food",
    "furniture",
    "device",
    "equipment",
    "material",
    "liquid",
    "background",
    "image",
    "photo",
}
PREP = {"cooking", "preparation", "pouring", "kitchen", "vendor"}
SERVED = {
    "dish",
    "food_dish",
    "plate",
    "bowl",
    "dessert",
    "meal",
    "beverage",
    "drink",
    "bread",
    "dining",
    "street_food",
}


def subjects(row):
    return row.get("tags", set()) - GENERIC


def link(a, b):
    """A possible editorial connection. Never infer chronology or identity."""
    common = subjects(a) & subjects(b)
    x, y = a["groups"], b["groups"]
    if (
        a.get("tags", set()) & PREP
        and b.get("tags", set()) & SERVED
        and not b.get("tags", set()) & PREP
    ):
        return "preparation to serving", 12
    if common:
        return min(common), 7
    specific = (x & y) - {"action", "detail", "place", "people"}
    if specific:
        return min(specific), 4
    if a.get("cue") == "gesture settles" and b.get("cue") == "face pause":
        return "gesture and pause", 7
    if "transit" in x and "place" in y:
        return "change of place", 2
    if "place" in x and "people" in y or "people" in x and "place" in y:
        return "person and place", 1
    return None, 0


def evaluate(seq):
    """Reward a supported change and charge for detours and unearned payoffs."""
    edges = [link(a, b) for a, b in pairwise(seq)]
    names = [s["name"] for s in seq]
    groups = [s["groups"] for s in seq]
    evidence = [subjects(s) for s in seq]
    counts = Counter(t for tags in evidence for t in tags)
    motif = min(
        (t for t in counts if counts[t] > 1),
        key=lambda t: (-counts[t], t),
        default=None,
    )
    gaps = [names[i + 1] for i, (_, weight) in enumerate(edges) if weight < 2]
    turn = max(
        range(1, len(seq) - 1),
        key=lambda i: (
            4 * bool(seq[i].get("cue"))
            + 3 * bool(groups[i] & {"action", "people", "detail"})
            + min(edges[i - 1][1], edges[i][1])
            + int(groups[i] != groups[0])
        ),
    )
    first, last = groups[0], groups[-1]
    changed = first != last or evidence[0] != evidence[-1]
    idea = "open montage"
    score = sum(min(7, w) for _, w in edges) / len(edges) - 4 * len(gaps)
    for i in range(1, len(seq) - 1):
        if max(edges[i - 1][1], edges[i][1]) < 2:
            score -= 9
        if (
            evidence[i - 1] & PREP
            and evidence[i + 1] & SERVED
            and "food" not in groups[i]
        ):
            score -= 14
    if edges[-1][0] == "preparation to serving":
        idea = "preparation to serving"
        score += 14
    elif (
        last & {"nature", "city", "place", "water"}
        and "detail" in first
        and (motif or not gaps)
    ):
        idea = "detail to setting"
        score += 9
    elif seq[-1].get("cue") == "face pause" and edges[-1][1]:
        idea = "action to pause" if "action" in groups[-2] else "human response"
        score += 7
    elif (
        "transit" in set.union(*groups[:-1])
        and "place" in last
        and "transit" not in last
        and edges[-1][1]
    ):
        idea = "approach to destination"
        score += 6
    elif motif and motif in evidence[0] & evidence[-1] and changed and not gaps:
        idea = "changed view of a motif"
        score += 9
    elif "people" in last and "people" not in first and not gaps:
        idea = "place to person"
        score += 6
    elif motif and changed:
        idea = "visual thread"
        score += 4
    elif not changed:
        score -= 4
    if evidence[-1] & PREP and any(tags & SERVED for tags in evidence[:-1]):
        score -= 9
    if motif and motif in evidence[-1] and changed:
        score += 3
    if not edges[-1][1]:
        score -= 4
    if seq[-1].get("cue") == "unfinished gesture":
        score -= 10
    return score, {
        "idea": idea,
        "motif": motif,
        "setup": names[0],
        "turn": names[turn],
        "ending": names[-1],
        "connections": [reason for reason, _ in edges],
        "gaps": gaps,
    }


def outlines(choices):
    drafts = []
    seen = set()
    for index, (_, seq, _, _, lengths) in enumerate(choices):
        _, story = evaluate(seq)
        key = (story["idea"], story["ending"])
        if key in seen:
            continue
        seen.add(key)
        drafts.append(
            (
                index,
                {
                    **story,
                    "shots": [
                        [s["name"], s["seconds"], n] for s, n in zip(seq, lengths)
                    ],
                },
            )
        )
        if len(drafts) == 3:
            break
    return drafts
