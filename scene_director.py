"""Offline scene search, rhythm planning, render and critique."""

import json
import math
import shutil
import tempfile
from pathlib import Path

import av
import numpy as np

import cinema
import motion_critique as mc
import narrative
import reference as ref
import scene_craft as craft
import scene_critic as critic
import story_first
import temporal_direction as td
import visual_editor as editor
import visual_learning as visual
import visual_reasoning as vr
from visual_tracks import action, track


def moments(clip):
    """Find local action peaks, reveals and holds across the entire indexed clip."""
    samples = np.asarray(clip["samples"], float)
    times = samples[:, 1]
    cuts = [(e["seconds"], e.get("settled_at", e["until"])) for e in clip["events"]]
    valid = []
    for i, t in enumerate(times):
        lo = max([0] + [b for _, b in cuts if b < t])
        hi = min([clip["duration"]] + [a for a, _ in cuts if a > t])
        if min(t - lo, hi - t) < 0.48 or any(a <= t <= b for a, b in cuts):
            continue
        before = samples[max(0, i - 2) : i + 1]
        after = samples[i : min(len(samples), i + 3)]
        move = samples[i, 2]
        settle = before[:, 2].max() - after[:, 2].mean()
        reveal = abs(before[0, 3:] - after[-1, 3:]).mean()
        value = (
            min(move, 13)
            + 0.55 * max(settle, 0)
            + 0.17 * min(reveal, 55)
            - max(move - 16, 0)
        )
        valid.append((float(t), lo, hi, float(value), float(move), float(settle)))
    if not valid:
        return []
    chosen = []
    for rank in [
        lambda x: x[3],
        lambda x: x[5] - 0.3 * x[4],
        lambda x: min(abs(x[0] - s[0]) for s in chosen),
    ]:
        free = [x for x in valid if all(abs(x[0] - s[0]) > 0.52 for s in chosen)]
        if free:
            chosen.append(max(free, key=rank))
    return chosen


def allocate(weights, caps, total, beats):
    """Water-fill durations and optionally snap interior cuts near supplied beat times."""
    if sum(caps) < total or total < 21 * len(caps) or min(caps) < 21:
        return None
    lengths = [21] * len(caps)
    for _ in range(total - sum(lengths)):
        j = min(
            (j for j in range(len(caps)) if lengths[j] < caps[j]),
            key=lambda k: lengths[k] / weights[k],
        )
        lengths[j] += 1
    for j in range(len(lengths) - 1):
        cut = sum(lengths[: j + 1])
        nearest = min(beats, key=lambda x: abs(x - cut), default=cut)
        diff = nearest - cut
        if (
            abs(diff) <= 4
            and 21 <= lengths[j] + diff <= caps[j]
            and 21 <= lengths[j + 1] - diff <= caps[j + 1]
        ):
            lengths[j] += diff
            lengths[j + 1] -= diff
    return lengths


def cue(tracks):
    """A local motion change, without interpreting the subject's intention."""
    hand = tracks.get("hand")
    if hand and hand["before"] > 0.018:
        if hand["after"] < 0.012 or (hand["tail"] is not None and hand["tail"] < 0.012):
            return "gesture settles"
        if hand["after"] > 0.018:
            return "unfinished gesture"
    face = tracks.get("face")
    if face and face["before"] > 0.012 and face["after"] < 0.5 * face["before"]:
        return "face pause"
    return None


def consequence(a, b):
    left, right = a["groups"], b["groups"]
    if (
        {"action", "food"} <= left
        and {"food", "detail"} <= right
        and "action" not in right
    ):
        return "preparation to food"
    if "transit" in left and "place" in right and "transit" not in right:
        return "arrival"
    if a.get("cue") == "gesture settles" and b.get("cue") == "face pause":
        return "gesture to pause"
    if (
        "action" in left
        and b.get("cue") == "face pause"
        and left & right - {"people", "action"}
    ):
        return "activity to pause"
    return None


def arc(seq):
    first, last = seq[0], seq[-1]
    shared = (first["groups"] & last["groups"]) - {"people", "action", "detail"}
    pivot = any(
        ("people" in s["groups"] or s["cue"] == "gesture settles")
        and not shared & s["groups"]
        for s in seq[1:-1]
    )
    result = consequence(seq[-2], last)
    if last["cue"] == "unfinished gesture":
        return "unresolved", -13
    if result:
        return "consequence", 10
    if shared and pivot:
        return "return", 10
    if last["cue"] in ("gesture settles", "face pause"):
        return "response", 8
    if "people" in last["groups"] and "people" not in first["groups"]:
        return "encounter", 4
    if "detail" in first["groups"] and "place" in last["groups"]:
        return "reveal", 6
    if last["groups"] == seq[-2]["groups"]:
        return "parallel", -4
    return "contrast", 0


CRAFT_FEATURES = frozenset({"composition", "progression", "grounding", "variety"})


def craft_features(combined, only):
    if only is None:
        return CRAFT_FEATURES if combined else frozenset()
    if combined or only not in CRAFT_FEATURES:
        raise ValueError("Select either --craft or one valid --craft-only mode")
    return frozenset([only])


def mine(clips, supplied, semantic=False, observe=None, features=frozenset()):
    rows = []
    samples = []
    for path, clip in clips:
        for t, lo, hi, value, move, settle in moments(clip):
            frames = visual.window(
                path, clip, t + np.array([-0.36, -0.16, 0, 0.16, 0.36])
            )
            samples.append(frames)
            rows.append(
                {
                    "id": clip["id"],
                    "shape": clip["shape"],
                    "name": path.name,
                    "seconds": t,
                    "lo": lo + 0.04,
                    "hi": hi - 0.08,
                    "energy": move,
                    "settle": settle,
                    "value": value,
                }
            )
    if not rows:
        return []
    batch = [f for frames in samples for f in frames]
    boxes = editor.rectangles(batch)
    missing = [i for i, r in enumerate(rows) if r["name"] not in supplied]
    labels = (
        narrative.classify([samples[i][j] for i in missing for j in (0, 2, 4)])
        if missing
        else []
    )
    inferred = {
        i: narrative.stable(labels[j * 3 : j * 3 + 3]) for j, i in enumerate(missing)
    }
    for i, (r, frames) in enumerate(zip(rows, samples)):
        area = boxes[5 * i : 5 * i + 5]
        faces = None if None in area else [box for x in area for box in x["face"]]
        obs = editor.features(frames[1:4], faces)
        obs["tracks"] = {
            k: track([(s or {}).get(k, []) for s in area], k) for k in ["hand", "face"]
        }
        obs["tracks"]["motion"] = action(frames)
        obs["pose"] = all(s and "hand" in s for s in area)
        tags = supplied.get(r["name"], inferred.get(i, set()))
        if faces and r["name"] not in supplied:
            tags = tags | {"face"}
        groups = narrative.themes(tags)
        gray = frames[2, ::4, ::4].mean(2)
        small = (
            frames[2]
            .reshape(9, frames.shape[1] // 9, 12, frames.shape[2] // 12, 3)
            .mean((1, 3))
        )
        detail = abs(np.diff(gray, axis=1)).mean() + abs(np.diff(gray, axis=0)).mean()
        footprint = small.mean(2)
        focus = float(max([(x2 - x) * (y2 - y) for x, y, x2, y2 in faces or []] or [0]))
        r.update(
            cue=cue(obs["tracks"]),
            obscured=bool(critic.visibility(frames[:, ::4, ::4].mean(3))),
            index=i,
            groups=groups,
            tags=tags,
            obs=obs,
            light=float(gray.mean()),
            detail=float(detail),
            color=small.mean((0, 1)),
            finger=footprint,
            face=focus,
            cap=int(30 * (r["hi"] - r["lo"])),
        )
        if features:
            r["craft_features"] = features
    if observe is not None:
        observe(rows, samples)
    if "composition" in features:
        for row, frames in zip(rows, samples, strict=True):
            row["framing"] = craft.framing(frames, row["face"])
    if semantic:
        vr.attach(rows, samples)
    return rows


def visual_link(a, b):
    """Favor a change in scale on a concrete subject, without inferring identity."""
    shared = (a.get("visible", set()) & b.get("visible", set())) - {
        "person",
        "face",
        "hand",
        "sky",
        "crowd",
        "walking",
        "running",
        "riding",
        "swimming",
        "eating",
        "drinking",
        "cooking",
        "pouring",
    }
    if not shared or "framing" not in a or "framing" not in b:
        return 0
    if a["framing"] != b["framing"]:
        return 6
    return -5 if a["visible"] == b["visible"] else 0


def relation(a, b):
    decision = visual.judge_shots(a["obs"], b["obs"], "cut")
    left, right = a["groups"], b["groups"]
    common = (a["tags"] & b["tags"]) - {
        "sky",
        "structure",
        "building",
        "outdoor",
        "indoor",
        "adult",
        "people",
        "person",
        "land",
        "liquid",
    }
    common &= set().union(*narrative.THEMES.values())
    diff = abs(a["finger"] - b["finger"]).mean()
    color = abs(a["color"] - b["color"]).mean()
    movement = np.dot(a["obs"]["move"], b["obs"]["move"]) > 0
    scale = abs(a["face"] - b["face"]) > 0.04 or abs(a["detail"] - b["detail"]) > 7
    lighting = abs(a["light"] - b["light"])
    penalty = decision["penalty"] * 0.48 + max(0, lighting - 47) * 0.28
    reason = "contrast"
    reward = 0
    if diff < 13 or (left == right and diff < 22):
        penalty += 32
        reason = "similar view"
    elif outcome := consequence(a, b):
        reward, reason = 17, outcome
    elif common and scale:
        reward, reason = 15, "scale change on " + min(common)
    elif movement:
        reward, reason = 10, "shared direction"
    elif (
        left & {"food", "detail", "place"}
        and "people" in right
        and "people" not in left
    ):
        reward, reason = 12, "human perspective"
    elif common:
        reward, reason = 7, "echo " + min(common)
    elif color < 14 and diff > 26:
        reward, reason = 8, "color rhyme"
    elif left & right:
        reward, reason = 5, "shared setting"
    if left == right and not scale:
        penalty += 10
    if "variety" in a.get("craft_features", ()):
        reward += craft.join(a, b)
    elif "visible" in a and "visible" in b:
        reward += visual_link(a, b)
    return float(reward - penalty), reason, decision["flags"]


def role(s, slot, intent, emotion):
    g = s["groups"]
    wanted = narrative.ARCS[intent][slot]
    beat = next((k for k in wanted if k in g), None)
    score = 10 if beat else -3
    if slot == 0 and ("place" in g or "detail" in g):
        score += 5
    face = s["obs"]["tracks"]["face"]
    if (
        slot in (2, 3)
        and face
        and face["before"] > 0.012
        and face["after"] < face["before"] * 0.5
    ):
        # A visible pause is a possible reaction, never evidence of a feeling.
        score += 6
        beat = beat or "face pause"
    if slot == 3:
        if emotion == "warmth" and "people" in g:
            score += 16
        if emotion == "wonder" and g & {"water", "nature", "place"}:
            score += 12
        score += min(5, max(-4, s["settle"])) - max(0, s["energy"] - 9)
    if slot in (1, 2):
        score += min(6, s["value"] * 0.4)
    return score, beat or "bridge"


def search(
    rows, intent, emotion, events, total, beats, construct=False, preferences=None
):
    edges = {}

    def edge(a, b):
        k = a["index"], b["index"]
        if k not in edges:
            edges[k] = relation(a, b)
        return edges[k]

    choices = []
    for count in range(3, min(total // 25, 12, len({s["id"] for s in rows})) + 1):
        beam = [(0, [], [], [])]
        for j in range(count):
            options = []
            slot = round(3 * j / (count - 1))
            for score, seq, roles, links in beam:
                for s in rows:
                    if any(q["id"] == s["id"] for q in seq):
                        continue
                    reward, beat = role(s, slot, intent, emotion)
                    if s["obscured"]:
                        reward -= 18
                    if s["cue"] == "gesture settles":
                        reward += 8
                    event = events[min(j, len(events) - 1)]
                    target = (
                        np.array(event["anchors"][int(j > 0)]).reshape(-1, 3).mean(0)
                    )
                    reward -= 0.07 * abs(s["color"] - target).mean()
                    reward -= max(0, 4 - s["detail"])
                    link = []
                    if seq:
                        value, reason, flags = edge(seq[-1], s)
                        reward += value
                        if "context" in s:
                            reward += 3 * vr.affinity(seq[-1], s)
                        # Keep connected middles in contention before beam pruning.
                        if construct:
                            reward += story_first.link(seq[-1], s)[1]
                        link = [(reason, flags)]
                    if len(seq) >= 2:
                        a, b = seq[-2:]
                        if (a["light"] - b["light"]) * (
                            s["light"] - b["light"]
                        ) > 42**2:
                            reward -= 22
                        if any(
                            abs(old["finger"] - s["finger"]).mean() < 11
                            for old in seq[:-1]
                        ):
                            reward -= 15
                    if slot == 3 and seq:
                        echo = (seq[0]["groups"] & s["groups"]) - narrative.GENERIC
                        if echo and seq[0]["groups"] != s["groups"]:
                            reward += 14 if emotion == "nostalgia" else 5
                        if seq[-1]["groups"] == s["groups"]:
                            reward -= 8
                    if j == count - 1:
                        structure, bonus = arc(seq + [s])
                        if construct:
                            story_score, _ = story_first.evaluate(seq + [s])
                            bonus = 0.4 * bonus + story_score
                        if "context" in s:
                            bonus += vr.evaluate(seq + [s])[0]
                        if "progression" in s.get("craft_features", ()):
                            bonus += craft.progress(seq + [s])
                        if preferences is not None:
                            bonus += td.score(seq + [s], emotion, preferences)
                        reward += bonus * count
                        if structure == "return" and emotion == "nostalgia":
                            reward += 5
                    options.append(
                        (score + reward, seq + [s], roles + [beat], links + link)
                    )
            ranked = sorted(options, key=lambda x: -x[0])
            # Reserve space for unlike openings and endings even if moments cluster.
            seen = set()
            beam = []
            for candidate in ranked:
                path = candidate[1]
                key = (
                    path[0]["id"],
                    path[-1]["id"],
                    arc(path)[0] if j == count - 1 else None,
                )
                if key not in seen:
                    beam.append(candidate)
                    seen.add(key)
                if len(beam) == 16:
                    break
            reserved = {id(c) for c in beam}
            beam.extend(c for c in ranked[:32] if id(c) not in reserved)
            beam = beam[:32]
        for score, seq, roles, links in beam:
            weights = [
                1 + min(0.45, s["detail"] / 55) - min(0.3, s["energy"] / 55)
                for s in seq
            ]
            weights[-1] += 0.43
            weights[0] += 0.25 if emotion == "nostalgia" else 0.08
            ref_intervals = np.diff([e["seconds"] for e in events])
            if len(ref_intervals):
                for j in range(count):
                    weights[j] *= float(
                        np.clip(
                            ref_intervals[j % len(ref_intervals)]
                            / max(0.1, np.median(ref_intervals)),
                            0.83,
                            1.17,
                        )
                    )
            lengths = allocate(weights, [s["cap"] for s in seq], total, beats)
            if not lengths:
                continue
            merit = score / count - abs(total / count - 46) * 0.13
            choices.append((merit, seq, roles, links, lengths))
    return sorted(choices, key=lambda r: -r[0])


def start_time(shot, n):
    if "slip_start" in shot:
        return shot["slip_start"]
    lead = 0.38 if shot["cue"] else 0.63 if shot["settle"] > 2 else 0.5
    start = max(shot["lo"], min(shot["hi"] - n / 30, shot["seconds"] - lead * n / 30))
    if shot.get("temporal", {}).get("peak") is not None:
        low, high = trim_limits(shot, n)
        if low <= high:
            return max(low, min(high, start))
    return start


def slips(shot, n):
    """Keep the selected action inside the new window, including tracked context."""
    start = start_time(shot, n)
    low, high = trim_limits(shot, n)
    return [
        start + d / 30
        for step in range(1, min(15, n // 3) + 1)
        for d in (-step, step)
        if low <= start + d / 30 <= high
    ]


def trim_limits(shot, n):
    center = shot["seconds"]
    margin = 0.36 if shot["cue"] else 0.16
    low = max(shot["lo"], center + margin - (n - 1) / 30)
    high = min(shot["hi"] - n / 30, center - margin)
    return td.bounds(shot, n, low, high)


def repair(path, choice, issues, sources):
    """Test local slips on luma proxies. The actual encode must pass a second check."""
    merit, seq, roles, links, lengths = choice
    if not issues:
        return None
    targets = {i for i, _ in issues}
    targets.update(
        i - 1
        for i, label in issues
        if i and label in {"brightness jump", "motion break", "repeated view"}
    )
    gray = critic.decode(path)
    revised = list(seq)
    remaining = set(issues)
    for i in sorted(targets):
        shot = seq[i]
        n = lengths[i]
        starts = slips(shot, n)
        if not starts:
            continue
        first = min(starts)
        count = n + round((max(starts) - first) * 30)
        frames = visual.window(sources[shot["id"]], shot, first + np.arange(count) / 30)
        samples = np.stack(
            [
                av.VideoFrame.from_ndarray(frame, "rgb24")
                .reformat(width=96, height=54, format="gray")
                .to_ndarray()
                for frame in frames
            ]
        )
        del frames
        offset = sum(lengths[:i])
        part = gray[offset : offset + n]
        original = part.copy()
        best = None
        for start in starts:
            k = round((start - first) * 30)
            part[:] = samples[k : k + n]
            flags = set(critic.inspect(gray, lengths))
            if flags < remaining:
                best = (start, part.copy())
                remaining = flags
                if not flags:
                    break
        if best is None:
            part[:] = original
        else:
            revised[i] = {**shot, "slip_start": best[0]}
            part[:] = best[1]
        if not remaining:
            break
    if remaining == set(issues):
        return None
    return merit, revised, roles, links, lengths


def render(path, seq, lengths, sources):
    shots = []
    with av.open(str(path), "w") as out:
        stream = out.add_stream("libx264", rate=30)
        for s, n in zip(seq, lengths):
            start = start_time(s, n)
            frames = visual.window(sources[s["id"]], s, start + np.arange(n) / 30)
            if not shots:
                stream.cctx.height, stream.cctx.width = frames.shape[1:3]
                stream.cctx.pix_fmt = "yuv420p"
            for rgb in frames:
                out.mux(stream.encode(av.VideoFrame.from_ndarray(rgb, "rgb24")))
            shots.append(
                {k: s[k] for k in ("id", "shape", "name", "seconds")}
                | {"start": round(start, 6), "themes": sorted(s["groups"])}
                | ({"framing": s["framing"]} if "framing" in s else {})
                | ({"temporal": s["temporal"]} if "temporal" in s else {})
                | ({"visible": sorted(s["visible"])} if "visible" in s else {})
            )
        out.mux(stream.encode())
    return shots


def revise(folder, choices, sources, semantic=False, motion=False):
    passes = []
    best = None
    choice = choices[0]
    locked = False
    fixed = None
    for attempt in range(1, 4):
        merit, seq, roles, links, lengths = choice
        path = folder / f"pass-{attempt}.mp4"
        shots = render(path, seq, lengths, sources)
        if motion:
            gray = critic.decode(path)
            issues = critic.inspect(gray, lengths)
            playback = mc.inspect(gray, lengths)
        else:
            issues = critic.review(path, lengths)
        score = float(merit) - sum(critic.WEIGHT[label] for _, label in issues)
        if motion:
            score -= sum(
                5 if flag == "screen reversal" else 9 for _, flag in playback["flags"]
            )
        structure = arc(seq)[0]
        passes.append(
            {
                "attempt": attempt,
                "structure": structure,
                "issues": issues,
                "rank": round(score, 2),
                "shots": [s["name"] for s in shots],
            }
        )
        if motion:
            passes[-1]["motion"] = playback
        if semantic:
            passes[-1]["visual"] = vr.evaluate(seq)[1]
        if attempt == 1 and issues:
            locked = True
            fixed = repair(path, choice, issues, sources)
        local = choice is fixed
        eligible = (
            not locked
            or attempt == 1
            or (local and set(issues) < set(passes[0]["issues"]))
        )
        if motion and local:
            # Timing repairs must not introduce another playback fault.
            eligible = eligible and {tuple(f) for f in playback["flags"]} <= {
                tuple(f) for f in passes[0]["motion"]["flags"]
            }
        if locked:
            passes[-1]["purpose"] = (
                "original" if attempt == 1 else "slip" if local else "alternate"
            )
        if eligible and (best is None or score > best[0]):
            best = (
                score,
                path,
                {
                    "status": "review",
                    "shots": shots,
                    "frames": lengths,
                    "roles": roles,
                    "links": links,
                    "selected": attempt,
                    "structure": structure,
                    "story": story_first.evaluate(seq)[1],
                    "cues": [s["cue"] for s in seq],
                    "passes": passes,
                },
            )
        if attempt == 1 and fixed is not None:
            choice = fixed
            continue
        if attempt == 3:
            break
        # Avoid the flagged moments and try a different shot order or ending.
        bad = {seq[i]["index"] for i, _ in issues}
        orders = {tuple(p["shots"]) for p in passes}
        alternatives = [
            c for c in choices if tuple(s["name"] for s in c[1]) not in orders
        ]
        explored = {p["structure"] for p in passes}
        endings = {p["shots"][-1] for p in passes}

        def contrast(c, explored=explored, endings=endings, bad=bad):
            other = c[1]
            fresh = arc(other)[0] not in explored
            new_end = other[-1]["name"] not in endings
            return (
                c[0]
                + 10 * fresh
                + 7 * new_end
                - 12 * sum(s["index"] in bad for s in other)
            )

        if not alternatives:
            break
        if attempt == 2 and not issues:
            alternatives = [
                c
                for c in alternatives
                if arc(c[1])[0] not in explored and c[0] >= best[0] - 14
            ]
            if not alternatives:
                break
        choice = max(alternatives, key=contrast)
    if locked:
        best[2]["repair"] = "slipped" if best[2]["selected"] != 1 else "review original"
    shutil.copyfile(best[1], folder / "scene.mp4")
    return best[2]


def plan(
    lib,
    items,
    paths,
    intent,
    note=None,
    shape=None,
    preview=None,
    emotion=None,
    seconds=6,
    beats=None,
    outline=False,
    take=None,
    construct=False,
    semantic=False,
    motion=False,
    qwen=False,
    craft_mode=False,
    craft_only=None,
    temporal=False,
    temporal_feedback=None,
    cinema_profile=None,
    location_audio=None,
):
    if location_audio and (not preview or outline):
        raise ValueError("--location-audio needs a rendered --preview")
    if location_audio and len({p.stem for p in paths}) != len(paths):
        raise ValueError("Distinct audio stems required")
    if cinema_profile and (outline or take is not None):
        raise ValueError("Cinema plans its own concepts before rendering")
    standards = cinema.profile(cinema_profile) if cinema_profile else []
    rejected = []
    if standards:
        temporal = True
        motion = True
    if temporal_feedback and not temporal:
        raise ValueError("--temporal-feedback requires --temporal")
    weights = td.learn(temporal_feedback) if temporal else None
    features = craft_features(craft_mode, craft_only)
    if craft_only == "grounding" and not qwen:
        raise ValueError("--craft-only grounding needs --qwen")
    if qwen and (outline or take is not None):
        raise ValueError(
            "--qwen is for automatic edits only, omit --outline and --take"
        )
    if motion and outline:
        raise ValueError("Motion critique requires a render, omit --outline")
    construct = construct or outline or take is not None
    if outline and (preview or take is not None):
        raise ValueError("Use --outline separately from --preview and --take")
    if not 3 <= len(paths) <= 12 or not 5 <= seconds <= 30:
        raise ValueError("Choose 3–12 selects and 5–30 seconds")
    ticks = json.loads(beats.read_text()) if beats else []
    if not isinstance(ticks, list) or not all(
        type(x) in (float, int) and math.isfinite(x) and x >= 0 for x in ticks
    ):
        raise ValueError("Expected nonnegative beat times in seconds")
    if preview:
        preview = preview.expanduser().resolve()
        if any((p / ".git").exists() for p in preview.parents):
            raise ValueError("Keep previews outside Git")
        if preview.exists():
            raise FileExistsError(preview)
    if len({p.name for p in paths}) != len(paths):
        raise ValueError("Choose distinct filenames")
    supplied = narrative.notes(note, [p.name for p in paths])
    excluded = {it["id"] for it in items}
    for item in items:
        events = [e for e in item["events"] if e["kind"] == "cut"]
        if len(events) >= 2:
            break
    else:
        return {"status": "need two cuts in one reference"}
    indexed = {}
    for p in paths:
        c = ref.index(lib, p)
        if c["id"] not in excluded and (not shape or c["shape"] == shape):
            indexed[c["id"]] = (p, c)
    reports = []

    def observe(rows, samples):
        import qwen_review

        if craft_only == "grounding":
            reports.append(qwen_review.observe_subjects(lib, rows, samples, supplied))
        else:
            reports.append(
                qwen_review.observe(
                    lib, rows, samples, supplied, advanced=craft_mode, measure=False
                )
            )

    choices = []
    for orient in sorted({c["shape"] for _, c in indexed.values()}):
        group = [(p, c) for p, c in indexed.values() if c["shape"] == orient]
        if len(group) < 3:
            continue
        rows = mine(group, supplied, semantic, observe if qwen else None, features)
        if standards:
            rows = cinema.screen(rows, rejected)
        if temporal:
            td.attach(rows, {c["id"]: p for p, c in group})
        choices.extend(
            search(
                rows,
                intent,
                emotion,
                events,
                round(seconds * 30),
                [round(30 * x) for x in ticks],
                construct,
                None if standards else weights,
            )
        )
    if standards:
        choices, ideas = cinema.shortlist(choices, standards, weights)
        if not choices:
            return {
                "status": "need more usable shots with motivated joins",
                "rejected": rejected,
            }
    if not choices:
        return {"status": "need more distinct same-shape shots with adequate handles"}
    choices.sort(key=lambda x: -x[0])
    if outline or take is not None:
        drafts = story_first.outlines(choices)
        if outline:
            if semantic:
                for index, draft in drafts:
                    draft["visual"] = vr.evaluate(choices[index][1])[1]
            return {
                "status": "outline",
                "intent": intent,
                "directions": [draft for _, draft in drafts],
            }
        if not 1 <= take <= len(drafts):
            raise ValueError("Choose a direction shown by --outline")
        # A chosen direction may be slipped but never replaced by a different story.
        choices = [choices[drafts[take - 1][0]]]
    sources = {i: p for i, (p, c) in indexed.items()}
    if preview:
        preview.mkdir(mode=0o700, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        result = revise(
            preview or Path(tmp),
            choices,
            sources,
            semantic,
            motion,
        )
    if qwen:
        if len(reports) == 1:
            result["qwen"] = reports[0]
        else:
            states = {r["status"] for r in reports}
            result["qwen"] = {
                "status": next(iter(states)) if len(states) == 1 else "partial",
                "groups": reports,
            }
    if temporal and "shots" in result:
        result["temporal"] = {
            "signature": td.signature(result["shots"]),
            "weights": weights,
        }
    if standards:
        result["cinema"] = {
            "standards": standards,
            "concepts": ideas,
            "rejected": rejected,
        }
    if location_audio:
        cinema.soundtrack(preview, result, location_audio)
    if not construct:
        result.pop("story", None)
    return dict(reference=item["id"], intent=intent, emotion=emotion, **result)


def brief(result):
    if "shots" not in result:
        return result
    selected = result["selected"]
    chosen = result["passes"][selected - 1]
    extra = {}
    if "av" in result:
        extra["review_file"] = "review.mp4"
    if "cinema" in result:
        extra["concepts"] = [i["concept"] for i in result["cinema"]["concepts"]]
    if "qwen" in result:
        extra["qwen"] = result["qwen"]["status"]
    if "motion" in chosen:
        extra["motion"] = chosen["motion"]["flags"]
    if "visual" in chosen:
        evidence = chosen["visual"]
        extra["visual"] = (
            evidence["gaps"] if evidence["status"] == "vision" else "unavailable"
        )
    return {
        **extra,
        "shots": [
            [s["name"], s["start"], n, role]
            for s, n, role in zip(result["shots"], result["frames"], result["roles"])
        ],
        "joins": [reason for reason, _ in result["links"]],
        "review": sorted({flag for _, flags in result["links"] for flag in flags}),
        **({"repair": result["repair"]} if "repair" in result else {}),
        "selected": selected,
        **(
            {"idea": result["story"]["idea"], "gaps": result["story"]["gaps"]}
            if "story" in result
            else {}
        ),
        "structure": result["structure"],
        "issues": result["passes"][selected - 1]["issues"],
    }
