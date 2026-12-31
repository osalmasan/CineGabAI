"""Check marked subject levels in decoded SDR proofs. Never prescribe a grade."""

from math import isfinite
from statistics import median

import numpy as np


def sample_plan(mark, start, end):
    ref = mark.get("exposure_ref", {})
    offset = ref.get("offset_ire", 0)
    if (
        not isinstance(offset, (float, int))
        or isinstance(offset, bool)
        or not isfinite(offset)
        or abs(offset) > 100
        or offset
        and (
            not isinstance(ref.get("reason"), str)
            or not ref["reason"].strip()
            or mark.get("look_anchor")
        )
    ):
        raise ValueError(
            "Document a finite signed difference from the zero-offset anchor"
        )
    patches = ref.get("patches", [])
    if patches == "skin":
        patches = mark.get("skin", [])
    result = {}
    for kind, points in [("subject", patches), ("protected", mark.get("protect", []))]:
        for frame, x, y, r in points:
            if (
                not all(type(v) is int for v in (frame, x, y, r))
                or not start <= frame < end
            ):
                raise ValueError("Supply integer exposure marks inside this shot")
            if kind == "subject" and frame in result:
                raise ValueError(
                    "Choose one comparable subject patch per sampled frame"
                )
            result.setdefault(frame, []).append((kind, x, y, r))
    return result


def read_patches(pair, bounds, frame, points, report, row):
    left, top, right, bottom = bounds
    for kind, x, y, r in points:
        if not 0 < r <= min(x - left, y - top, right - x, bottom - y):
            raise ValueError("Exposure patch outside active picture")
        item = dict(kind=kind, frame=frame)
        for key, image in zip(("before", "after"), pair, strict=True):
            rgb = image[y - r : y + r, x - r : x + r]
            item[key] = dict(
                ire=float(rgb.mean((0, 1)) @ [0.2126, 0.7152, 0.0722] * 100 / 255),
                clipped=float((rgb == 255).any(axis=2).mean()),
                black=float((rgb == 0).all(axis=2).mean()),
            )
        for metric, label in [
            ("clipped", "channel clipping"),
            ("black", "black crush"),
        ]:
            if item["after"][metric] > 0:
                report["issues"].append([frame, f"{kind} {label}"])
        row.setdefault("exposure_samples", []).append(item)


def check_matches(report, plan):
    """Compare actual subject levels to a chosen anchor and across marked cuts."""
    anchors = {}
    start = 0
    for shot, mark in zip(report["shots"], plan, strict=True):
        scene = mark.get("scene")
        ref = mark.get("exposure_ref", {})
        points = [
            p
            for row in shot["frames"]
            for p in row.get("exposure_samples", [])
            if p["kind"] == "subject"
        ]
        data = shot["exposure"] = dict(
            start=start,
            scene=scene,
            name=ref.get("name"),
            offset_ire=ref.get("offset_ire", 0),
            reason=ref.get("reason"),
        )
        if scene and mark.get("look_anchor") is True:
            if scene in anchors:
                raise ValueError("Select one exposure anchor per lighting group")
            anchors[scene] = (shot["id"], data)
        if (
            isinstance(data["name"], str)
            and data["name"].strip()
            and len({p["frame"] for p in points}) >= 2
            and not (
                ref.get("patches") == "skin"
                and (
                    mark.get("skin_hold")
                    or any(s["after"]["angle"] is None for s in shot["skin"])
                )
            )
        ):
            for side in ("before", "after"):
                data[side + "_ire"] = median(p[side]["ire"] for p in points)
            if (
                points[0]["frame"] != start
                or points[-1]["frame"] != start + mark["frames"] - 1
            ):
                report["issues"].append([start, "unverified subject edges"])
            else:
                data["entry_ire"], data["exit_ire"] = (
                    points[i]["after"]["ire"] for i in (0, -1)
                )
        start += mark["frames"]

    previous = None
    for i, shot in enumerate(report["shots"]):
        data = shot["exposure"]
        scene, start = data["scene"], data["start"]
        anchor_id, anchor = anchors.get(scene, (None, {}))
        data["anchor"] = anchor_id
        if "after_ire" not in anchor:
            report["issues"].append([start, "unverified exposure anchor"])
        elif "after_ire" not in data or data["name"] != anchor["name"]:
            report["issues"].append([start, "unverified exposure reference"])
        else:
            if (
                report["stage"] == "match"
                and data is anchor
                and abs(data["after_ire"] - data["before_ire"]) > 3
            ):
                report["issues"].append([start, "exposure anchor moved"])
            for side in ("before", "after"):
                data[side + "_delta_ire"] = data[side + "_ire"] - anchor[side + "_ire"]
            data["residual_ire"] = data["after_delta_ire"] - data["offset_ire"]
            if abs(data["residual_ire"]) > 3:
                report["issues"].append([start, "subject exposure mismatch"])
            if (
                previous
                and previous["scene"] == scene
                and "residual_ire" in previous
                and "exit_ire" in previous
                and "entry_ire" in data
            ):
                delta = (data["entry_ire"] - data["offset_ire"]) - (
                    previous["exit_ire"] - previous["offset_ire"]
                )
                report["cuts"][i - 1]["subject_residual_ire"] = delta
                if abs(delta) > 3:
                    report["issues"].append([start, "subject cut mismatch"])
        previous = data
