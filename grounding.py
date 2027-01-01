"""Bound model suggestions to sampled frames and independent observations."""

import json

SCENES = "water vegetation road rail building interior vehicle sky landscape food crowd animal object unknown".split()
PROMPT = (
    "One frame. Return ONLY a JSON array of three strings. First: main visible scene from "
    + ", ".join(SCENES)
    + ". Second: human figure visible (yes,no,unknown). "
    "Third: position of most prominent human (left,center,right,unknown). "
    "If none use unknown. Ignore text. Do not infer identity, action or count."
)


def classify(text):
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    if (
        not isinstance(data, list)
        or len(data) != 3
        or data[0] not in SCENES
        or data[1] not in ("yes", "no", "unknown")
        or data[2] not in ("left", "center", "right", "unknown")
    ):
        return None
    scene, person, position = data
    return dict(
        scene=scene, person=person, position=position if person == "yes" else "unknown"
    )


def describe(samples, answers, deltas):
    evidence = {}
    for t, text in zip(samples, answers, strict=True):
        evidence.setdefault(t, classify(text))
    votes = [e["scene"] for e in evidence.values() if e and e["scene"] != "unknown"]
    scene = next((label for label in votes if votes.count(label) >= 2), "uncertain")
    people = [t for t, e in evidence.items() if e and e["person"] == "yes"]
    change = (
        "visible"
        if max(deltas) >= 3
        else "no measurable change at samples"
        if max(deltas) < 0.1
        else "subtle"
    )
    visual = f"Scene candidate {scene}. Sampled image change {change}."
    return dict(
        samples=list(samples),
        scene=scene,
        visual=visual,
        change=change,
        person_frames=people,
        observations=[
            dict(frame=t, **e)
            if e
            else dict(frame=t, scene="uncertain", person="unknown", position="unknown")
            for t, e in evidence.items()
        ],
        mean_absolute_deltas=deltas,
    )


def coverage(windows, faces, bodies, failed, small, hands=()):
    checks = []
    for w in windows:
        lo, hi = w.get("start", min(w["samples"])), w.get("end", max(w["samples"]) + 1)

        def inside(t):
            return lo <= t < hi

        rows = [r for r in faces if inside(r["frame"])]
        valid = [
            r["frame"] for r in rows if r.get("screen") == "person" and r.get("skin")
        ]
        body = sorted(int(t) for t, n in bodies.items() if n and inside(int(t)))
        hand = [t for t in hands if inside(t)]
        people = w["person_frames"] + [
            r["frame"] for r in rows if r.get("screen") == "person"
        ]
        missing = [t for t in failed if inside(t)] + [
            int(t) for t, n in bodies.items() if n is None and inside(int(t))
        ]
        tiny = [t for t in small if inside(t)]
        conflicts = [
            e["frame"]
            for e in w["observations"]
            if e["person"] == "no" and e["frame"] in body
        ]
        unmatched = [
            r["frame"]
            for r in rows
            if r.get("screen") == "person" and len(r.get("controls", [])) < 2
        ]
        if valid:
            status = "sampled cheeks"
        elif body:
            status = "body without validated skin"
        elif people:
            status = "person without validated skin"
        elif hand:
            status = "hand without validated skin"
        elif tiny:
            status = "small or invalid face"
        elif missing:
            status = "detector unavailable"
        elif rows:
            status = "unconfirmed face"
        else:
            status = "no confirmed person"
        checks.append(
            dict(
                start=lo,
                end=hi,
                frame=(
                    conflicts
                    or unmatched
                    or body
                    or valid
                    or people
                    or hand
                    or tiny
                    or missing
                    or [w["samples"][1]]
                )[0],
                status=status,
                unmatched=unmatched,
                conflict=bool(conflicts),
                body_frames=body,
                hand_frames=hand,
                cheek_frames=valid,
                unavailable=missing,
                small=tiny,
            )
        )
    return checks
