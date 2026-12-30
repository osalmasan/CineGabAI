"""Evidence-based, associative four-shot scenes. No identity or emotion inference."""

import itertools
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

import divergence
import reference as ref

THEMES = {
    "place": "street market architecture structure building cityscape skyscraper landscape scenery mountain hill valley lake river beach coastline forest park garden temple bridge tower village town plaza harbor landmark",
    "transit": "airport station train airplane aircraft bus transportation vehicle car road highway railway rail railroad bicycle motorcycle boat ship ferry taxi travel luggage backpack conveyance platform",
    "people": "people person human crowd portrait face traveler passenger group vendor performer",
    "action": "action walking running cooking pouring climbing dancing playing swimming riding working shopping hand gesture preparation vendor",
    "detail": "detail closeup flower plant sign signage menu fruit bowl dish cup plate drink beverage dessert bread food meal utensil food_dish cooking",
    "food": "food meal market vendor restaurant kitchen cooking dining dish street_food cafe table beverage dessert bowl bread plate drink",
    "water": "water river lake sea ocean boat bridge coastline harbor beach waterfall",
    "city": "street market urban road building cityscape skyscraper traffic sign plaza crowd sidewalk architecture",
    "nature": "flower tree forest sun sunset sky land mountain hill valley waterfall vegetation garden plant landscape scenery",
}
THEMES = {k: set(v.split()) for k, v in THEMES.items()}
ARCS = {
    "discovery": (
        ("place", "transit", "nature"),
        ("action", "people", "transit"),
        ("detail", "food", "action"),
        ("people", "nature", "water", "place"),
    ),
    "journey": (
        ("transit", "place"),
        ("transit", "action"),
        ("transit", "people", "water"),
        ("place", "nature", "city"),
    ),
    "encounter": (
        ("place", "city", "food"),
        ("people", "action"),
        ("action", "detail", "food"),
        ("people",),
    ),
}
GENERIC = {"people", "place", "action", "detail"}


def classify(images):
    if sys.platform != "darwin":
        return [None] * len(images)
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, frame in enumerate(images):
            p = Path(tmp) / f"{i}.jpg"
            Image.fromarray(frame).save(p, quality=92)
            paths.append(p)
        try:
            proc = subprocess.run(
                ["swift", Path(__file__).with_suffix(".swift"), *paths],
                capture_output=True,
                check=True,
                timeout=60,
            )
            result = json.loads(proc.stdout)
            if len(result) == len(images):
                return result
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return [None] * len(images)


def stable(batch):
    counts = Counter(t for row in batch for t in set(row or []))
    return {t for t, v in counts.items() if v >= 2}


def notes(path, names):
    if path is None:
        return {}
    if len(names) != len(set(names)):
        raise ValueError("Shot notes require distinct filenames")
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or not set(data) <= set(names):
        raise ValueError("Use candidate filenames for notes")
    for tags in data.values():
        if (
            not isinstance(tags, list)
            or len(tags) > 12
            or not all(
                isinstance(t, str) and re.fullmatch("[a-z][a-z0-9_]{0,31}", t)
                for t in tags
            )
        ):
            raise ValueError("Supply up to twelve lowercase tags per clip")
    return {k: set(v) for k, v in data.items()}


def themes(tags):
    return {name for name, words in THEMES.items() if tags & words}


def arc(labels, intent):
    groups = [themes(tags) for tags in labels]
    beats = [
        next((g for g in wanted if g in observed), "other")
        for wanted, observed in zip(ARCS[intent], groups)
    ]
    score = sum(12 for beat in beats if beat != "other") + 4 * len(
        set(beats) - {"other"}
    )
    links = []
    for a, b in itertools.pairwise(groups):
        common = sorted((a & b) - GENERIC)
        relation = None
        if "transit" in a and "place" in b and "transit" not in b:
            relation = "arrival"
        elif "place" in a and "people" in b and "people" not in a:
            relation = "introduce people"
        elif "action" in a and "detail" in b and "detail" not in a:
            relation = "closer look"
        elif "detail" in a and "people" in b and "people" not in a:
            relation = "return to people"
        links.append(relation or (common[0] if common else None))
        if relation:
            score += 9
        elif common:
            score += 5
        if a == b:
            score -= 12
    if (groups[0] & groups[-1]) - GENERIC and groups[0] != groups[-1]:
        score += 5
    return score, beats, links


def render(folder, shots, paths, counts=(36, 36, 36, 36)):
    import visual_learning as v

    folder = folder.expanduser().resolve()
    if any((p / ".git").exists() for p in folder.parents):
        raise ValueError("Keep previews outside Git")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    frames = [
        v.window(paths[s["id"]], s, s["seconds"] + (np.arange(count) - count // 2) / 30)
        for s, count in zip(shots, counts, strict=True)
    ]
    v.encode(folder / "scene.mp4", np.concatenate(frames))


def plan(lib, items, paths, intent, note=None, shape=None, preview=None, emotion=None):
    import visual_learning as v

    if not 4 <= len(paths) <= 12:
        raise ValueError("Choose four to twelve local selects")
    supplied = notes(note, [p.name for p in paths])
    source = next(
        (
            (it, [e for e in it["events"] if e["kind"] == "cut"])
            for it in items
            if sum(e["kind"] == "cut" for e in it["events"]) >= 2
        ),
        None,
    )
    if source is None:
        return {"status": "need two cuts in one reference"}
    item, events = source
    indexed = [(p, ref.index(lib, p)) for p in paths]
    paths_by_id = {c["id"]: p for p, c in indexed}
    excluded = {it["id"] for it in items}
    rows = []
    for event in events[:2]:
        targets = np.array(
            [[0, 0, m, *a] for m, a in zip(event["motion"], event["anchors"])]
        )
        for orient in sorted({c["shape"] for _, c in indexed}):
            if shape and orient != shape:
                continue
            for pair in ref.rank_pairs(
                targets, indexed, excluded, 0.72, 132, orient, False
            ):
                if max(pair[k]["cost"] for k in ("out", "in")) <= 95:
                    rows.append(
                        ((pair["cost"], item["id"], event["start"]), item, event, pair)
                    )
    if len({r[0][2] for r in rows}) < 2:
        return {"status": "no match"}
    graded, evidence = v.assess(rows, paths_by_id, all_rows=True)

    def key(s):
        return s["id"], s["seconds"]

    shots = {key(r[3][k]): r[3][k] for r in rows for k in ("out", "in")}
    keys = [k for k, s in shots.items() if s["name"] not in supplied]
    images = [
        frame
        for k in keys
        for frame in v.window(
            paths_by_id[k[0]], shots[k], k[1] + np.array([-0.4, 0, 0.4])
        )
    ]
    detections = classify(images) if images else []
    tags = {k: stable(detections[i * 3 : i * 3 + 3]) for i, k in enumerate(keys)}
    for k, s in shots.items():
        if s["name"] in supplied:
            tags[k] = supplied[s["name"]]
        elif evidence[k]["faces"]:
            tags[k].add("face")
    candidates = []
    best = None
    first, second = (
        [r for r in graded if r[2]["start"] == e["start"]] for e in events[:2]
    )
    bridges = {}
    for x in first:
        for y in second:
            seq = [pair[side] for pair in (x[3], y[3]) for side in ("out", "in")]
            if len({s["id"] for s in seq}) < 4 or len({s["shape"] for s in seq}) != 1:
                continue
            labels = [tags[key(s)] for s in seq]
            if sum(bool(themes(t)) for t in labels) < 3:
                continue
            bonus, beats, links = arc(labels, intent)
            mid = key(seq[1]), key(seq[2])
            if mid not in bridges:
                bridges[mid] = v.judge_shots(evidence[mid[0]], evidence[mid[1]], "cut")
            bridge = bridges[mid]
            cost = x[0][0] + y[0][0] + bridge["penalty"] - bonus
            row = cost, seq, beats, links, [x[4], bridge, y[4]]
            if emotion:
                candidates.append(row)
            if best is None or cost < best[0]:
                best = row
    if best is None:
        return {
            "status": "no semantic evidence"
            if len({s["id"] for s in shots.values() if themes(tags[key(s)])}) < 3
            else "no compatible sequence"
        }

    def describe(best):
        _, seq, beats, links, checks = best
        result = {
            "status": "associative draft",
            "intent": intent,
            "review": [i + 1 for i, beat in enumerate(beats) if beat == "other"],
            "reference": item["id"],
            "cuts": [e["start"] for e in events[:2]],
            "links": links,
            "checks": checks,
            "shots": [
                {
                    **s,
                    "beat": beat,
                    "evidence": sorted(tags[key(s)] & set().union(*THEMES.values())),
                    "source": "notes" if s["name"] in supplied else "vision",
                }
                for s, beat in zip(seq, beats)
            ],
        }
        return result

    result = describe(best)
    if emotion:
        options = divergence.select(
            best, candidates, lambda s: themes(tags[key(s)]), emotion
        )
        drafts = [
            dict(
                describe(row), treatment=mode, aim=idea, frames=divergence.RHYTHM[mode]
            )
            for row, mode, idea in options
        ]
        original = dict(
            result,
            treatment="original",
            frames=[36] * 4,
            aim="preserve the original order",
        )
        if preview:
            preview = preview.expanduser().resolve()
            if any((p / ".git").exists() for p in preview.parents):
                raise ValueError("Keep previews outside Git")
            preview.mkdir(mode=0o700, parents=True, exist_ok=False)
            for draft in [original, *drafts]:
                render(
                    preview / draft["treatment"],
                    draft["shots"],
                    paths_by_id,
                    draft["frames"],
                )
        if not drafts:
            return dict(original, fallback="insufficient distinct evidence")
        return dict(drafts[0], alternatives=[original, *drafts[1:]])
    if preview:
        render(preview, result["shots"], paths_by_id)
    return result


def brief(result):
    if "shots" not in result:
        return result
    extra = {
        k: result[k] for k in ("treatment", "frames", "aim", "fallback") if k in result
    }
    if result.get("alternatives"):
        extra["alternatives"] = [
            {
                "treatment": d["treatment"],
                "aim": d["aim"],
                "review": d["review"],
                "flags": [flag for check in d["checks"] for flag in check["flags"]],
            }
            for d in result["alternatives"]
        ]
    return {
        **extra,
        **{
            k: result[k]
            for k in ("status", "intent", "reference", "cuts", "links", "review")
        },
        "shots": [[s["name"], s["seconds"], s["beat"]] for s in result["shots"]],
        "flags": [c["flags"] for c in result["checks"]],
    }
