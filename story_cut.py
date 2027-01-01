"""Offline editorial comparisons from checked, source-annotated moments."""

import argparse
import json
from itertools import pairwise, product
from math import isfinite
from pathlib import Path

STAGES = ("setup", "beat", "change", "payoff")
TREATMENTS = ("chronological", "payoff-first", "return")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _validate(rows, spec):
    required = {
        "id",
        "path",
        "stamp",
        "fps",
        "frames",
        "in",
        "out",
        "order",
        "stage",
        "purpose",
        "protect",
    }
    if any(not required.issubset(r) for r in rows):
        raise ValueError("Incomplete source or story evidence")
    if not all(_text(spec.get(k)) for k in ("question", "change", "payoff")):
        raise ValueError("Describe the opening question, visible change and payoff")
    if not 3 <= len(rows) <= 12 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Supply 3–12 distinct checked moments")
    if any(
        type(spec.get(k)) != int or spec[k] < low
        for k, low in (("frames", 1), ("revision", 0))
    ):
        raise ValueError("Invalid duration or revision")
    rate = spec.get("fps", rows[0]["fps"])
    if (
        not isfinite(rate)
        or rate <= 0
        or spec.get("treatment", "chronological") not in TREATMENTS
    ):
        raise ValueError("Invalid rate or treatment")
    for r in rows:
        if any(
            not 0 <= r[k] <= 1 for k in ("entry_x", "exit_x") if r.get(k) is not None
        ):
            raise ValueError("Focal coordinates must be normalized")
        if not isinstance(r["protect"], list) or len(r["protect"]) != 2:
            raise ValueError("Expected a protected interval")
        start, end = r["protect"]
        if (
            r.get("checked") is not True
            or not all(_text(r.get(k)) for k in ("purpose", "path", "stamp", "id"))
            or not all(
                type(v) == int
                for v in (start, end, r["in"], r["out"], r["frames"], r["order"])
            )
            or not 0 <= r["in"] <= start < end <= r["out"] <= r["frames"]
            or r["stage"] not in STAGES
            or not isfinite(r["fps"])
            or r["fps"] <= 0
            or r.get("movement") not in (None, -1, 0, 1)
        ):
            raise ValueError(f"Check moment and source evidence for {r['id']}")
        if r.get("role") == "reaction" and not _text(r.get("reaction_evidence")):
            raise ValueError("Verify the reaction or mark it as an unrelated cutaway")
    return rate


def _join(a, b):
    x, y = a.get("movement"), b.get("movement")
    same = a.get("place") and a.get("place") == b.get("place")
    if not a.get("place") or not b.get("place") or x is None or y is None:
        return "unknown", -2
    if not same:
        return "associative", 0
    if (
        a.get("exit_x") is not None
        and b.get("entry_x") is not None
        and abs(a["exit_x"] - b["entry_x"]) > 0.55
    ):
        return "eye jump", -6
    if x * y < 0:
        return "reversal", -10
    return ("match" if x * y else "neutral"), 1


def _timing(seq, target, fps):
    # Give each action its complete gesture, then distribute spare frames
    # according to role, capped by the checked source window.
    from editorial import ROLES

    lengths = [b - a for a, b in (s["protect"] for s in seq)]
    caps = [s["out"] - s["in"] for s in seq]
    if not sum(lengths) <= target <= sum(caps):
        return None
    desired = [
        max(n, round(fps * ROLES.get(s.get("role"), (None, None, 3))[2]))
        for n, s in zip(lengths, seq)
    ]
    while left := target - sum(lengths):
        active = [i for i, n in enumerate(lengths) if n < caps[i]]
        total = sum(desired[i] for i in active)
        for i in active:
            lengths[i] += min(
                caps[i] - lengths[i],
                target - sum(lengths),
                max(1, left * desired[i] // total),
            )
    shots = []
    cursor = 0
    for s, n in zip(seq, lengths):
        a, b = s["protect"]
        lo = max(s["in"], min(s["out"] - n, (a + b - n) // 2))
        shots.append(dict(s, record=cursor, **{"in": lo, "out": lo + n}))
        cursor += n
    return shots, sum(abs(n - d) for n, d in zip(lengths, desired)) / fps


def _candidate(seq, kind, target, rate, *, economy=False):
    if (
        len(seq) < 3
        or seq[0]["stage"] != "setup"
        or seq[-1]["stage"] != "payoff"
        or sum(s["stage"] == "change" for s in seq) != 1
    ):
        return
    if any(s["stage"] in ("setup", "payoff") for s in seq[1:-1]):
        return
    if kind == "return":
        # Bring a later echo of the opening back after the payoff.
        if len(seq) < 4 or not seq[0].get("motif"):
            return
        if seq[-1].get("motif") != seq[0]["motif"]:
            if seq[-2]["stage"] != "beat" or seq[-2].get("motif") != seq[0]["motif"]:
                return
            seq = seq[:-2] + [seq[-1], seq[-2]]
    if kind == "payoff-first":
        seq = seq[-1:] + seq[:-1]
    if economy and any(s.get("reveals") == seq[-1]["id"] for s in seq[:-1]):
        return
    if economy:
        end = seq[-1]
        lead = end["reveal"] - end.get("lead_frames", 0)
        window = dict(
            end,
            protect=[min(lead, end["protect"][0]), end["protect"][1]],
            out=end.get("finish_by", end["out"]),
        )
        seq = seq[:-1] + [window]
    timed = _timing(seq, target, rate)
    if not timed:
        return
    shots, cost = timed
    for i, s in enumerate(shots):
        for t in shots[:i]:
            if s["path"] == t["path"] and max(s["in"], t["in"]) < min(
                s["out"], t["out"]
            ):
                return
    joins = []
    score = -cost
    for a, b in pairwise(shots):
        label, value = _join(a, b)
        score += value
        joins.append(
            {"frame": b["record"], "before": a["id"], "after": b["id"], "kind": label}
        )
    score += 2 * len({s["purpose"] for s in shots}) - 3 * (
        len(shots) - len({s["purpose"] for s in shots})
    )
    result = {"shots": shots, "joins": joins, "score": round(score, 4)}
    if economy:
        import payoff

        payoff.rank(result, rate)
    return result


def plan(rows, spec):
    rate = _validate(rows, spec)
    economy = spec.get("economy", False)
    if type(economy) != bool:
        raise ValueError("Expected boolean economy flag")
    if economy:
        import payoff

        payoff.validate(rows, spec)
    excluded = {
        r["id"]: "incompatible rate" for r in rows if abs(r["fps"] - rate) > 0.001
    }
    excluded_rate = set(excluded)
    groups = {}
    for r in sorted(rows, key=lambda r: r["order"]):
        if r["id"] not in excluded:
            groups.setdefault(r["order"], []).append(r)
    options = []
    for group in groups.values():
        if len({r["stage"] for r in group}) != 1:
            raise ValueError("Alternates must serve the same stage")
        options.append(group + [None] if group[0]["stage"] == "beat" else group)
    best = {}
    omissions = {}
    if economy:
        # Evaluate the strongest supported final image first. If it cannot
        # fit, try a weaker ending without relaxing protected ranges.
        if not options or options[-1][0]["stage"] != "payoff":
            raise ValueError(f"No final payoff at the target rate. {excluded}")
        options[-1].sort(key=lambda r: r["strength"] if r else 0, reverse=True)
        options.reverse()
    for selected in product(*options):
        if economy:
            selected = selected[::-1]
            if (
                best
                and selected[-1]["strength"]
                < best["chronological"]["shots"][-1]["strength"]
            ):
                break
        seq = [s for s in selected if s]
        for kind in ("chronological",) if economy else TREATMENTS:
            result = _candidate(seq, kind, spec["frames"], rate, economy=economy)
            if not result:
                continue
            if kind not in best or result["score"] > best[kind]["score"]:
                best[kind] = result
            for r in rows:
                if r not in seq:
                    key = (kind, r["id"])
                    omissions[key] = max(
                        omissions.get(key, float("-inf")), result["score"]
                    )
    if not best:
        raise ValueError(
            f"No safe story at this length. Check stages, rates, overlaps and handles. {excluded}"
        )
    kind = spec.get("treatment") or max(best, key=lambda k: best[k]["score"])
    if kind not in best:
        raise ValueError("Requested treatment lacks support")
    result = best[kind]
    if economy:
        result["trials"] = payoff.compare(result, rows, spec["frames"], rate)
    ids = {s["id"] for s in result["shots"]}
    for r in rows:
        if r["id"] not in ids:
            excluded.setdefault(
                r["id"], "alternate or hold wins on continuity and timing"
            )
    for j, next_cut in zip(result["joins"], result["shots"][1:]):
        after = next(s for s in rows if s["id"] == j["after"])
        before = next(s for s in rows if s["id"] == j["before"])
        cut = next(s for s in result["shots"] if s["id"] == j["before"])
        # Delay this join while retaining the next gesture and exact runtime.
        limit = min(before["out"] - cut["out"], next_cut["protect"][0] - next_cut["in"])
        for other in result["shots"]:
            if (
                other["path"] == cut["path"]
                and other["in"] >= cut["out"]
                and other != next_cut
            ):
                limit = min(limit, other["in"] - cut["out"])
        j["options"] = {
            "straight": result["score"],
            "hold_frames": limit,
            "without_next": omissions.get((kind, j["after"])),
            "replacements": [
                r["id"]
                for r in rows
                if r["order"] == after["order"]
                and r["id"] != after["id"]
                and r["id"] not in excluded_rate
            ],
        }
    report = dict(
        spec=spec,
        rows=rows,
        frames=spec["frames"],
        fps=rate,
        treatment=kind,
        alternatives=best,
        excluded=excluded,
        omissions={s["id"]: omissions.get((kind, s["id"])) for s in result["shots"]},
        **result,
    )
    if "music" in spec:
        from music_cut import apply
        return apply(report)
    return report


def feedback(report, frame, note):
    """Attach a post-viewing observation to one source frame and revision."""
    if type(frame) != int or not 0 <= frame < report["frames"] or not _text(note):
        raise ValueError("Supply an in-range frame and observation")
    shot = next(s for s in reversed(report["shots"]) if s["record"] <= frame)
    return {
        "id": shot["id"],
        "revision": report["spec"]["revision"],
        "record": frame,
        "source_frame": shot["in"] + frame - shot["record"],
        "note": note,
    }


def picture(report):
    return [
        {k: s[k] for k in ("id", "path", "frames", "fps", "in", "out", "record")}
        for s in report["shots"]
    ]


def verify(report, actual):
    from broll import stamp

    if (
        not report
        or report != plan(report["rows"], report["spec"])
        or picture(report) != actual
    ):
        raise ValueError("Story or picture list changed")
    if any(stamp(Path(r["path"])) != r["stamp"] for r in report["rows"]):
        raise ValueError("Source changed. Refresh proof.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("rows", "brief", "report"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    report = plan(json.loads(args.rows.read_text()), json.loads(args.brief.read_text()))
    verify(report, picture(report))
    with args.report.open("x") as out:
        json.dump(report, out, indent=2)
