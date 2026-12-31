"""SDR display signal review. Values are screening cues, never grading targets."""

from math import ceil
from statistics import median

import numpy as np


STYLISTIC = {"raised floor", "dominant highlights", "weak separation"}


def measure_luma(y):
    """Measure a 2D active picture in IRE equivalents, preserving excursions."""
    y = np.asarray(y, dtype=np.float32)
    if y.ndim != 2 or not y.size or not np.isfinite(y).all():
        raise ValueError("Expected finite picture luma")
    p1, p10, p50, p90, p99, p999 = np.percentile(y, [1, 10, 50, 90, 99, 99.9])
    # Neighbour differences inside bright areas exclude hard edges against dark objects.
    bright = y >= 85
    texture = []
    for axis in (0, 1):
        if y.shape[axis] < 2:
            continue
        z = np.moveaxis(y, axis, 0)
        valid = (z[:-1] >= 85) & (z[1:] >= 85)
        if valid.any():
            texture.append(np.abs(z[:-1][valid] - z[1:][valid]))
    detail = float(np.mean(np.concatenate(texture))) if texture else None

    def pct(mask):
        return float(mask.mean() * 100)

    return dict(
        p01=float(p1),
        p50=float(p50),
        p99=float(p99),
        dark_pct=pct(y <= 10),
        floor_pct=pct(y <= 1),
        bright_pct=pct(bright),
        hot_pct=pct(y >= 90),
        ceiling_pct=pct(y >= 99),
        span=float(p90 - p10),
        lower=float(p50 - p10),
        upper=float(p90 - p50),
        shoulder=float(p999 - p90),
        tail=float(p999 - p99),
        texture=detail,
    )


def flags(m):
    if m["dark_pct"] < 1 and m["p01"] > 10:
        yield "raised floor"
    if m["floor_pct"] >= 2:
        yield "shadow pileup"
    if m["hot_pct"] >= 20 or m["bright_pct"] >= 35:
        yield "dominant highlights"
    if m["span"] < 30 or min(m["lower"], m["upper"]) < 6:
        yield "weak separation"
    if m["ceiling_pct"] >= 1 or (
        m["hot_pct"] >= 10 and m["shoulder"] < 2 and m["tail"] < 0.5
    ):
        yield "highlight plateau"


def summarize(rows, intent=None, *, start=0):
    """Aggregate over time, retaining short endpoint events for manual review."""
    if not rows:
        raise ValueError("No active picture")
    intent = {} if intent is None else intent
    preserve = intent.get("preserve", [])
    reason = intent.get("reason")
    if (
        not isinstance(preserve, list)
        or not set(preserve) <= STYLISTIC
        or preserve
        and (not isinstance(reason, str) or not reason.strip())
    ):
        raise ValueError(
            "Name supported tonal exceptions and document their motivation"
        )
    events = {}
    for i, m in enumerate(rows, start):
        for key in flags(m):
            events.setdefault(key, dict(first=i, count=0))["count"] += 1
    persistent = [
        k
        for k, v in events.items()
        if k not in STYLISTIC or v["count"] >= ceil(len(rows) * 0.5)
    ]
    stats = {}
    for key in rows[0]:
        values = [r[key] for r in rows if r[key] is not None]
        stats[key] = round(median(values), 3) if values else None
    return dict(
        median=stats,
        events=events,
        holds=[k for k in persistent if k not in preserve],
        preserved=[k for k in persistent if k in preserve],
        reason=reason,
    )


def review(report, plan, measurements):
    holds = report["tonal_holds"] = []
    rejected = set()
    start = 0
    for shot, mark, (before, after) in zip(
        report["shots"], plan, measurements, strict=True
    ):
        intent = mark.get("tonal_intent")
        base = summarize(before, intent, start=start)
        result = summarize(after, intent, start=start)
        shot["tonal"] = dict(
            start=start,
            before=base,
            after=result,
            introduced=[k for k in result["holds"] if k not in base["holds"]],
        )
        for key in result["holds"]:
            holds.append([result["events"][key]["first"], key])
        # Paired controls catch compression below the nominal white ceiling.
        loss = {}
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            if min(a["bright_pct"], b["bright_pct"]) < 2:
                continue
            if a["shoulder"] >= 5 and b["shoulder"] < a["shoulder"] * 0.4:
                loss.setdefault("shoulder compression", start + i)
            if (
                a["texture"] is not None
                and a["texture"] >= 0.1
                and b["texture"] is not None
                and b["texture"] < a["texture"] * (0.5 if a["texture"] >= 1 else 0.2)
            ):
                loss.setdefault("highlight texture loss", start + i)
        for key, frame in loss.items():
            holds.append([frame, key])
            result["holds"].append(key)
            shot["tonal"]["introduced"].append(key)
        if result["holds"] or (report.get("stage") == "look" and base["holds"]):
            rejected.add(shot["id"])
            shot["tonal"]["anchor_eligible"] = False
        else:
            shot["tonal"]["anchor_eligible"] = True
        start += mark["frames"]
    for shot in report["shots"]:
        for source in (shot, shot.get("exposure", {})):
            if source.get("anchor") in rejected:
                # Keep the requested ID for diagnosis. Never approve it as a match.
                shot["rejected_anchor"] = source["anchor"]
                if (
                    shot["id"] == source["anchor"]
                    and not shot["tonal"]["after"]["holds"]
                ):
                    holds.append([shot["tonal"]["start"], "weak pre-look anchor"])
                break
