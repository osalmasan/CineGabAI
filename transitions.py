"""Offline editorial decisions and native-control handoffs. Zero-based [start,end)."""

import hashlib
import json
import math
from dataclasses import asdict
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

from resolve_edition import FEATURES, Edition
from story_cut import picture
from story_cut import verify as story_verify

VERSION = 1
FUSION = {
    "triptych",
    "mosaic",
    "silhouette",
    "smear",
    "burst",
    "carry",
    "inset",
    "prelap",
    "landing",
    "frozen_cutout",
    "subject_flicker",
    "speed_ramp",
    "tile_wipe",
    "strip_reveal",
}
ALIASES = {
    "flicker": "subject_flicker",
    "zoom": "zoom_push",
    "whip": "pan_slide",
    "grid": "tile_wipe",
    "text_scramble": "scramble",
}
ROUTES = {
    "subject_flicker": "flicker",
    "mosaic": "mosaic",
    "hyper_slide": "hyper_slide",
    "zoom_push": "zoom_push",
    "speed_ramp": "speed_ramp",
    "scramble": "scramble",
}
EDIT = {"zoom_push", "pan_slide"}
SFX = {
    "pan_slide": "air whoosh",
    "hyper_slide": "air whoosh",
    "zoom_push": "soft air rush",
    "tile_wipe": "staggered mechanical clicks",
    "subject_flicker": "short click",
    "frozen_cutout": "camera shutter",
    "strip_reveal": "paper flick",
    "smear": "air whoosh",
    "speed_ramp": "soft whoosh",
    "mosaic": "staggered mechanical clicks",
}


def recipe(name, edition=None):
    key = "_".join(name.lower().replace("-", " ").split())
    key = ALIASES.get(key, key)
    if key not in FUSION | EDIT | {"cut", "hyper_slide", "dissolve", "scramble"}:
        raise ValueError("Unknown transition recipe")
    edition = edition or Edition("portable")
    route = ROUTES.get(key, "transition")
    if route in FEATURES:
        route = edition.choose(route)
    actual = key if route == ROUTES.get(key, "transition") else route
    return dict(
        name=key,
        route=route,
        selected=actual,
        version=VERSION,
        native="Edit" if actual in EDIT | {"dissolve", "cut"} else "Fusion",
        builder="edit-keys"
        if actual in EDIT
        else "loader-prototype"
        if actual in FUSION
        else "manual",
        sound=SFX.get(actual),
        fallback="cut",
    )


def fingerprint(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def fit(a, b, bounds, before, after, overlap, samples=None):
    """Check both visible spans, actual extra source use and protected gestures."""
    if any(type(n) != int or n < 1 for n in (before, after)):
        raise ValueError("Positive whole frame spans required")
    reasons = []
    left, right = bounds[a["id"]], bounds[b["id"]]
    if before > a["out"] - a["in"] or after > b["out"] - b["in"]:
        reasons.append("visible length")
    if overlap:
        if a["out"] + after > left["out"]:
            reasons.append("outgoing")
        if b["in"] - before < right["in"]:
            reasons.append("incoming")
    if a["out"] - before < a["protect"][1] or b["in"] + after > b["protect"][0]:
        reasons.append("protected action")
    if samples is not None:
        if len(samples) != 2:
            raise ValueError("Both retime curves required")
        for seq, row, n, shot in zip(
            samples, (left, right), (before, after), (a, b), strict=True
        ):
            if (
                len(seq) != (before + after if overlap else n)
                or any(
                    type(x) not in (int, float)
                    or not row["in"] <= x <= row["out"] - 1
                    or shot["protect"][0] <= x < shot["protect"][1]
                    for x in seq
                )
                or any(x >= y for x, y in pairwise(seq))
            ):
                reasons.append("retime")
                break
    return reasons


def keys(kind, t, before, after, strength, direction):
    if kind not in EDIT:
        return []
    if not 0.02 <= strength <= 0.5 or direction not in (-1, 1):
        raise ValueError("Check transform")
    result = []
    for i in range(-before, after):
        u = (i + before) / (before - 1) if i < 0 else (after - 1 - i) / (after - 1)
        mag = strength * u * u
        if kind == "zoom_push" and i >= 0:
            mag *= 0.52
        pan = (
            (1 if i < 0 else -1) * direction * mag * 0.46 if kind == "pan_slide" else 0
        )
        result.append([t + i, round(1 + mag, 7), round(pan, 7)])
    return result


def plan(story, cues, *, mode="adaptive", edition=None, sound_hash=None):
    story_verify(story, picture(story))
    if mode not in ("clean", "manual", "adaptive"):
        raise ValueError("Invalid treatment")
    edition = edition or Edition("portable")
    fps = story["spec"].get("music", {}).get("fps", story["fps"])
    by_frame = {c["frame"]: c for c in cues}
    if len(by_frame) != len(cues) or any(type(t) != int for t in by_frame):
        raise ValueError("One cue per join")
    rows = {s["id"]: s for s in story["rows"]}
    joins = []
    last = None
    marks = story.get("music", {}).get("markers", [])
    for a, b in pairwise(story["shots"]):
        t = b["record"]
        c = by_frame.pop(t, dict(kind="cut", reason="Preserve continuity"))
        if type(c.get("tail", 0)) != int or c.get("tail", 0) < 0:
            raise ValueError("Expected nonnegative tail in frames")
        rec = recipe(c["kind"], edition)
        kind = rec["selected"]
        left = c.get("before", 6)
        right = c.get("after", 6)
        if any(type(x) != int or x < 2 for x in (left, right)):
            raise ValueError("Need two or more frames per side")
        overlap = kind not in EDIT | {
            "cut",
            "subject_flicker",
            "scramble",
            "speed_ramp",
        }
        margin = 2 if mode == "adaptive" else 0
        limit_a = a["out"] - a["protect"][1] - margin
        limit_b = b["protect"][0] - b["in"] - margin
        if overlap:
            limit_a = min(limit_a, b["in"] - rows[b["id"]]["in"])
            limit_b = min(limit_b, rows[a["id"]]["out"] - a["out"])
        if (
            c.get("allow_shorten")
            and not c.get("samples")
            and min(limit_a, limit_b) >= 3
        ):
            left = min(left, limit_a)
            right = min(right, limit_b)
        issues = (
            fit(a, b, rows, left, right, overlap, c.get("samples"))
            if kind != "cut"
            else []
        )
        if kind != "cut" and not issues and (left > limit_a or right > limit_b):
            issues.append("gesture margin")
        if kind == "speed_ramp" and not c.get("samples"):
            issues.append("missing retime map")
        if kind == "manual" or kind != rec["name"]:
            issues.append("review edition fallback")
        if not c.get("reason", "").strip():
            raise ValueError("Describe the editorial purpose")
        if kind != "cut":
            if c.get("faces_safe") is not True or c.get("face_seam"):
                issues.append("face risk")
            if c.get("stable") is not True:
                issues.append("unstable landing")
            if c.get("opposed") or c.get("focus_gap", 1) > 0.3:
                issues.append("continuity")
            if c.get("flags"):
                issues.extend(c["flags"])
            if kind in {"carry", "silhouette", "prelap", "frozen_cutout"} and not c.get(
                "coverage"
            ):
                issues.append("unverified cover")
            if last and t - left < last["end"]:
                issues.append("overlapping controls")
            if mode == "adaptive":
                if c.get("motivation") not in (
                    "scale",
                    "motion",
                    "reveal",
                    "time",
                    "callback",
                    "chapter",
                ):
                    issues.append("no story benefit")
                if last and t - last["frame"] < float(Fraction(str(fps))) * 3.5:
                    issues.append("density")
                if (
                    last
                    and kind == last["selected"]
                    and t - last["frame"] < float(Fraction(str(fps))) * 8
                ):
                    issues.append("repeat")
                if c.get("sound_bridge"):
                    issues.append("audio carries join")
        choice = "cut" if issues or mode == "clean" else kind
        anchor = [
            m
            for m in marks
            if m.get("confirmed")
            and abs(m["frame"] - t) <= 2
            and m["role"] in ("drop", "return", "downbeat")
        ]
        sound = (
            "keep" if anchor or c.get("sound_bridge") or choice == "cut" else "audition"
        )
        e = dict(
            frame=t,
            start=t - left if choice != "cut" else t,
            end=t + right if choice != "cut" else t,
            requested=rec["name"],
            selected=choice,
            route=rec["route"] if choice != "cut" else "cut",
            recipe=rec,
            sources=[a["id"], b["id"]],
            reason=c["reason"],
            issues=issues,
            alternative="audio bridge" if c.get("sound_bridge") else "clean cut",
            keys=keys(
                choice, t, left, right, c.get("strength", 0.16), c.get("direction", 1)
            ),
            handles=[rows[a["id"]]["out"] - a["out"], b["in"] - rows[b["id"]]["in"]],
            sound=dict(
                action=sound,
                query=rec["sound"] if sound == "audition" else None,
                music=[m["role"] for m in anchor],
                tail=c.get("tail", 0),
            ),
        )
        joins.append(e)
        if choice != "cut":
            last = e
    if by_frame:
        raise ValueError("Cue does not match this picture")
    result = dict(
        version=VERSION,
        revision=story["spec"]["revision"],
        story=fingerprint(story),
        frames=story["frames"],
        fps=str(fps),
        mode=mode,
        edition=json.loads(json.dumps(asdict(edition))),
        sound_hash=sound_hash,
        cues=cues,
        joins=joins,
    )
    return dict(result, id=fingerprint(result))


def verify(story, report, *, sound_hash=None):
    if report != plan(
        story,
        report["cues"],
        mode=report["mode"],
        edition=Edition(**report["edition"]),
        sound_hash=sound_hash,
    ):
        raise ValueError("Transition, source or soundtrack changed")


def native(event, evidence):
    """Check operator readback after reopen. Never infer a live pass from a template."""
    probe = evidence.get("probe")
    if (
        not isinstance(probe, list)
        or len(probe) != 3
        or not all(type(x) in (int, float) and math.isfinite(x) for x in probe)
        or probe[0] != probe[2]
        or probe[0] == probe[1]
    ):
        return False
    return bool(
        event["selected"] != "cut"
        and all(
            evidence.get(k) is True
            for k in ("linked", "active", "reopened", "reversible")
        )
        and all(evidence.get(k) == event[k] for k in ("sources", "route", "keys"))
        and (
            event["keys"]
            or (
                evidence.get("graph_verified") is True
                and evidence.get("recipe") == event["selected"]
                and evidence.get("span") == [event["start"], event["end"]]
            )
        )
    )


def changes(report):
    """Build review intervals for resolve_workflow.effect_passes."""
    return [
        dict(
            kind=e["route"],
            start=e["start"],
            end=min(report["frames"], e["end"] + e["sound"]["tail"]),
            depends=[str(s) for s in e["sources"]],
        )
        for e in report["joins"]
        if e["selected"] != "cut"
    ]


def coverage(outgoing, incoming, frames):
    """Locate the first majority-incoming frame of a source-revealing wipe."""
    import numpy as np

    a, b, x = (np.asarray(v, dtype=float) for v in (outgoing, incoming, frames))
    if a.shape != x.shape or b.shape != x.shape or x.ndim != 3 or len(x) < 4:
        raise ValueError("Need aligned source plates")
    valid = np.abs(a - b) >= 12
    count = valid.sum((1, 2))
    if np.any(count < 0.2 * x[0].size):
        return None
    da, db = np.abs(x - a), np.abs(x - b)
    if np.any(((np.minimum(da, db) > 8) & valid).sum((1, 2)) > 0.15 * count):
        return None
    fraction = ((db < da) & valid).sum((1, 2)) / count
    if (
        fraction[0] > 0.25
        or fraction[-1] < 0.75
        or np.min(np.diff(fraction)) < -0.08
        or np.max(np.diff(fraction)) > 0.45
    ):
        return None
    return int(np.argmax(fraction >= 0.5))


def crossover(outgoing, incoming, frames):
    """Estimate the blend crossover against independent aligned source samples."""
    import numpy as np

    a, b, x = (np.asarray(v, dtype=float) for v in (outgoing, incoming, frames))
    if a.shape != x.shape or b.shape != x.shape or len(x) < 4:
        raise ValueError("Need aligned source plates")
    d = (b - a).reshape(len(x), -1)
    residual = (x - a).reshape(d.shape)
    power = np.mean(d * d, axis=1)
    if np.any(power < 16):
        return None
    alpha = np.mean(d * residual, axis=1) / power
    if (
        not np.isfinite(alpha).all()
        or alpha[0] > 0.25
        or alpha[-1] < 0.75
        or np.min(np.diff(alpha)) < -0.06
        or np.max(np.diff(alpha)) > 0.4
        or abs(residual - d * alpha[:, None]).mean() > 5
    ):
        return None
    return int(np.argmax(alpha >= 0.5))


GRADUAL = {"dissolve": crossover, "tile_wipe": coverage, "strip_reveal": coverage}


def inspect(report, clean, control, actual, plates=None):
    """Measure the entire output against a separate control and the untreated edit."""
    import numpy as np

    base, ref, out = (np.asarray(v, dtype=np.float32) for v in (clean, control, actual))
    if (
        base.shape != ref.shape
        or ref.shape != out.shape
        or out.ndim != 3
        or len(out) != report["frames"]
        or not all(np.isfinite(v).all() for v in (base, ref, out))
    ):
        raise ValueError("Expected three aligned grayscale sequences")
    active = np.zeros(len(out), dtype=bool)
    issues = []
    observed = {}

    def delta(v):
        return np.abs(v).mean(axis=(1, 2))

    err = delta(out - ref)
    for e in report["joins"]:
        if e["selected"] == "cut":
            continue
        a, b, t = e["start"], e["end"], e["frame"]
        active[a:b] = True
        signal = delta(ref[a:b] - base[a:b])
        if (
            signal.max() < 1
            or err[a:b].max() > 4
            or err[a:b].sum() > 0.35 * signal.sum() + 0.25 * (b - a)
        ):
            issues.append([t, "missing or different effect"])
            continue
        if e["selected"] in GRADUAL:
            pair = (plates or {}).get(str(t))
            x = GRADUAL[e["selected"]](*pair, out[a:b]) if pair is not None else None
            if x is None or abs(x + a - t) > 1:
                issues.append([t, "unverified crossover"])
            else:
                observed[str(t)] = x + a
        elif not e["keys"]:
            issues.append([t, "requires recipe-specific observation"])
    for i in np.flatnonzero((~active) & ((err > 2) | (delta(ref - base) > 2))):
        issues.append([int(i), "outside effect"])
    motion = delta(np.diff(out, axis=0))
    target = delta(np.diff(ref, axis=0))
    for i in np.flatnonzero((motion < 0.08) & (target > 1)):
        issues.append([int(i + 1), "held frame"])
    for i in np.flatnonzero(np.abs(out.mean((1, 2)) - ref.mean((1, 2))) > 7):
        issues.append([int(i), "luma excursion"])
    for v, w in [
        (out[:, 0], ref[:, 0]),
        (out[:, -1], ref[:, -1]),
        (out[:, :, 0], ref[:, :, 0]),
        (out[:, :, -1], ref[:, :, -1]),
    ]:
        for i in np.flatnonzero((v.mean(1) < 4) & (w.mean(1) > 16)):
            issues.append([int(i), "exposed border"])
    return dict(
        passed=not issues,
        issues=issues[:30],
        count=len(issues),
        observed=observed,
        max_error=float(err.max()),
        plan=report["id"],
    )


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def bind(story, report, archive, *, sound=None):
    verify(story, report, sound_hash=digest(sound) if sound else None)
    return dict(
        plan=report, archive=str(Path(archive).resolve()), sha256=digest(archive)
    )


def validate(story, manifest, *, sound=None):
    if manifest != bind(story, manifest["plan"], manifest["archive"], sound=sound):
        raise ValueError("Transition controls changed")


def check(story, manifest, gray, rate, *, sound=None):
    import numpy as np

    validate(story, manifest, sound=sound)
    report = manifest["plan"]
    if Fraction(report["fps"]) != Fraction(rate):
        raise ValueError("Transition rate changed")
    with np.load(manifest["archive"], allow_pickle=False) as data:
        plates = {}
        for e in report["joins"]:
            t = str(e["frame"])
            if e["selected"] in GRADUAL and "out" + t in data and "in" + t in data:
                plates[t] = (data["out" + t], data["in" + t])
        return inspect(report, data["clean"], data["control"], gray, plates)


def delivery(story, manifest, path, *, sound=None):
    import av

    with av.open(str(path)) as c:
        rate = c.streams.video[0].average_rate
        gray = [
            f.reformat(width=96, height=54, format="gray").to_ndarray()
            for f in c.decode(video=0)
        ]
    result = check(story, manifest, gray, rate, sound=sound)
    if not result["passed"]:
        raise ValueError("Exported transition differs from control")
    return result


def export(story, report, source, destination, *, sound=None):
    """Copy only supported straight-cut FCPXML. Leave source clips and role audio linked."""
    import xml.etree.ElementTree as ET
    from urllib.parse import unquote, urlparse

    verify(story, report, sound_hash=digest(sound) if sound else None)
    tree = ET.parse(source)
    fps = Fraction(report["fps"])
    resources = {a.get("id"): a for a in tree.find("resources")}
    seq = tree.find("project/sequence")
    clips = seq.find("spine")

    def sec(value):
        return Fraction(value.removesuffix("s"))

    fmt = resources[seq.get("format")]
    if (
        len(tree.findall(".//sequence")) != 1
        or len(clips) != len(story["shots"])
        or sec(seq.get("duration")) * fps != report["frames"]
        or sec(fmt.get("frameDuration")) * fps != 1
    ):
        raise ValueError("Wrong sequence clock or length")
    if sound:
        linked = tree.findall(".//asset-clip/asset-clip")
        roles = json.loads(Path(sound).read_text())["tracks"]
        if len(linked) != len(roles) or {c.get("name") for c in linked} != set(roles):
            raise ValueError("Check role count")
        for clip in linked:
            role = clip.get("name")
            uri = resources[clip.get("ref")].find("media-rep").get("src")
            if (
                role not in roles
                or int(clip.get("lane")) != -roles[role]
                or Path(unquote(urlparse(uri).path)).resolve()
                != Path(sound).resolve().parent / (role + ".wav")
                or sec(clip.get("offset")) != sec(clips[0].get("start"))
                or sec(clip.get("start")) != 0
                or sec(clip.get("duration")) * fps != report["frames"]
            ):
                raise ValueError("Changed soundtrack placement")
    tree.find("project").set("name", Path(destination).stem)
    controls = {}
    for e in report["joins"]:
        if e["selected"] == "cut":
            continue
        if not e["keys"]:
            raise ValueError("Native graph or host transition required")
        controls.update({t: (z, x) for t, z, x in e["keys"]})
    for shot, clip in zip(story["shots"], clips, strict=True):
        if (
            clip.tag != "asset-clip"
            or clip.get("srcEnable") != "video"
            or any(c.tag not in ("asset-clip", "marker") for c in clip)
        ):
            raise ValueError("Require unmodified source video")
        asset = resources[clip.get("ref")]
        uri = urlparse(asset.find("media-rep").get("src"))
        start = sec(clip.get("start"))
        if (
            uri.scheme != "file"
            or Path(unquote(uri.path)).resolve() != Path(shot["path"]).resolve()
            or (start - sec(asset.get("start"))) * fps != shot["in"]
            or sec(clip.get("offset")) * fps != shot["record"]
            or sec(clip.get("duration")) * fps != shot["out"] - shot["in"]
        ):
            raise ValueError("Stale source or edit point")
        points = [
            t
            for t in sorted(controls)
            if shot["record"] <= t < shot["record"] + shot["out"] - shot["in"]
        ]
        if not points:
            continue
        node = ET.Element("adjust-transform", scale="1 1", position="0 0")
        clip.insert(0, node)
        for param in ("scale", "position"):
            curve = ET.SubElement(
                ET.SubElement(node, "param", name=param), "keyframeAnimation"
            )
            for t in points:
                z, x = controls[t]
                pos = x * 100 * int(fmt.get("width")) / int(fmt.get("height"))
                value = f"{z} {z}" if param == "scale" else f"{pos:.8f} 0"
                ET.SubElement(
                    curve,
                    "keyframe",
                    time=str(start + Fraction(t - shot["record"]) / fps) + "s",
                    value=value,
                    interp="linear",
                )
    with Path(destination).open("xb") as f:
        f.write(
            b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
            + ET.tostring(tree.getroot())
        )


def main():
    import argparse

    from resolve_edition import MODES

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("story", type=Path)
    parser.add_argument("cues", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--mode", choices=["clean", "manual", "adaptive"], default="adaptive"
    )
    parser.add_argument("--edition", choices=MODES, default="portable")
    parser.add_argument("--sound", type=Path)
    parser.add_argument("--controls", type=Path)
    parser.add_argument("--xml", type=Path)
    args = parser.parse_args()
    story = json.loads(args.story.read_text())
    report = plan(
        story,
        json.loads(args.cues.read_text()),
        mode=args.mode,
        edition=Edition(args.edition),
        sound_hash=digest(args.sound) if args.sound else None,
    )
    data = (
        bind(story, report, args.controls, sound=args.sound)
        if args.controls
        else report
    )
    with args.output.open("x") as f:
        json.dump(data, f, indent=2)
    if args.xml:
        export(
            story,
            report,
            args.xml,
            args.output.with_suffix(".fcpxml"),
            sound=args.sound,
        )


if __name__ == "__main__":
    main()
