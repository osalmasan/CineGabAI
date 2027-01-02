"""Versioned, offline color evidence for a locked sequence. Never connects to an editor."""

from collections import Counter
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

import color_direction as direction
import color_trials

import grading_intelligence as gi

STAGES = (
    "camera",
    "cst",
    "baseline",
    "rough",
    "balance",
    "exposure",
    "skin",
    "match",
    "technical",
    "look",
    "post",
    "qc",
)
MEASURED = STAGES[2:8] + ("post",)
ACTIONS = ("init", "record", "reset", "sequence", "status")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def label(row, key):
    text = row.get(key)
    require(
        isinstance(text, str)
        and text.strip().casefold()
        not in ("", "na", "n/a", "none", "unknown", "tbd", "done", "ok", "placeholder"),
        f"Provide {key}",
    )
    return text.strip()


def number(n, lo, hi):
    require(
        type(n) in (int, float) and lo <= n <= hi and math.isfinite(n),
        f"Expected finite measurement in {lo}..{hi}",
    )


def vector(row, key, ranges):
    vals = row.get(key)
    require(isinstance(vals, list) and len(vals) == len(ranges), f"Invalid {key}")
    for n, limit in zip(vals, ranges):
        number(n, 0, limit)
    return vals


def validate_scope(row, clip):
    require(
        row.get("source") in ("native", "render"),
        "Identify native scopes or a render estimate",
    )
    require(
        type(row.get("frame")) is int and 0 <= row["frame"] < clip["frames"],
        "Frame outside clip",
    )
    low, mid, high = vector(row, "waveform", [100] * 3)
    require(low <= mid <= high, "Unordered waveform")
    for k in ("black", "clipped"):
        number(row.get(k), 0, 1)
    require(row["black"] + row["clipped"] <= 1, "Inconsistent endpoint fractions")
    if row.get("rgb") is None:
        require(row.get("wb") == "hold", "No reliable neutral. Hold global WB")
        label(row, "neutral_exception")
    else:
        label(row, "neutral")
        vector(row, "rgb", [100] * 3)
    if clip["skin"]:
        vector(row, "skin", [360, 1])
    if row.get("verdict") == "pass" and (
        low > 10 or row["clipped"] > 0.01 or row["black"] > 0.01
    ):
        label(row, "tonal_review")


def inventory(data):
    label(data, "operator")
    label(data, "timeline")
    rows = data.get("clips")
    require(isinstance(rows, list) and rows, "Supply timeline clips in edit order")
    clips = {}
    groups = {}
    for row in rows:
        require(isinstance(row, dict), "Invalid clip")
        key = label(row, "id")
        group = label(row, "group")
        anchor = label(row, "anchor")
        label(row, "camera")
        require(
            key == row["id"]
            and key not in clips
            and groups.setdefault(group, anchor) == anchor,
            "Duplicate ID or inconsistent lighting anchor",
        )
        require(
            type(row.get("skin")) is bool
            and type(row.get("frames")) is int
            and row["frames"] > 0,
            "Set skin and positive frame count",
        )
        clips[key] = dict(row, passes={}, hold=None)
    for group, anchor in groups.items():
        require(
            anchor in clips and clips[anchor]["group"] == group,
            "Anchor outside lighting group",
        )
    return clips


def current(c):
    return next((s for s in STAGES if s not in c["passes"]), "complete")


def source(run):
    if not run.state.exists():
        return "standalone", "finish"
    s = json.loads(run.state.read_text())
    return str(s["revision"]), s["phase"]


def load(run):
    rev, phase = source(run)
    path = run.dir / f"color-{rev}.json"
    state = (
        json.loads(path.read_text())
        if path.exists()
        else dict(version=0, revision=rev, clips={}, history=[], sequence=None)
    )
    require(state["revision"] == rev, "Color revision mismatch")
    return path, state, phase


def fingerprint(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def read_scopes(row, shot, start, clip):
    frame = row.get("frame")
    require(type(frame) is int and 0 <= frame < clip["frames"], "Frame outside clip")
    value = shot["frames"][frame]["after"]

    def check(key, actual):
        require(
            key not in row or row[key] == actual,
            "Reading differs from batch proof: " + key,
        )
        row[key] = actual

    check("waveform", [value[k] * 100 for k in ("low", "mid", "high")])
    for k in ("black", "clipped"):
        check(k, value[k])

    def patch(key):
        return next(
            (p["after"] for p in shot[key] if p["frame"] == start + frame), None
        )

    rgb = patch("parade")
    if rgb is not None:
        check("rgb", [v * 100 for v in rgb])
    else:
        require(row.get("rgb") is None, "Missing marked neutral")
    if clip["skin"]:
        skin = patch("skin")
        require(skin is not None, "Missing marked skin")
        check("skin", [skin["angle"] % 360, skin["chroma"]])


def proof(path, stage, clips, row):
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    require(
        isinstance(data, dict)
        and data.get("stage") == stage
        and data.get("issues") == []
        and not data.get("tonal_holds"),
        "Missing or flagged batch proof",
    )
    if stage == "look":
        digest = label(data, "render_sha256")
        require(
            len(digest) == 64 and all(c in "0123456789abcdef" for c in digest),
            "Regenerate the look batch report",
        )
        row["render_sha256"] = digest
        row["reference_sha256"] = data.get("reference_sha256")
    rows = data.get("review")
    require(
        isinstance(rows, list) and len(rows) == len(clips), "Incomplete batch coverage"
    )
    shots = data.get("shots")
    require(
        isinstance(shots, list) and len(shots) == len(clips), "Missing batch scopes"
    )
    start = 0
    for c, r, shot in zip(clips.values(), rows, shots):
        end = start + c["frames"] - 1
        require(
            isinstance(r, dict)
            and (r.get("id"), r.get("start"), r.get("end"), r.get("issues"))
            == (c["id"], start, end, [])
            and not r.get("balance_action"),
            "Wrong or flagged shot in batch proof",
        )
        require(
            shot.get("id") == c["id"]
            and shot.get("scene") == c["group"]
            and len(shot.get("frames", [])) == c["frames"],
            "Batch shot/group mismatch",
        )
        require(
            shot.get("exposure", {}).get("anchor") == c["anchor"]
            and shot.get("anchor", c["anchor"]) == c["anchor"],
            "Batch anchor differs",
        )
        phase = "match" if stage == "match" else "post"
        previous = c["passes"].get(phase)
        if previous:
            require(
                previous["shot_hash"] == fingerprint(shot),
                "Changed shot " + c["id"] + " needs reset at " + phase,
            )
        if stage == "look":
            require(
                fingerprint([v["before"] for v in shot["frames"]])
                == c["passes"]["match"]["control"],
                "Look does not start from matched scopes",
            )
        if c["id"] == row["clip"]:
            row["shot_hash"] = fingerprint(shot)
            row["control"] = fingerprint([v["after"] for v in shot["frames"]])
            if row.get("source") == "render":
                read_scopes(row, shot, start, c)
        start = end + 1
    return hashlib.sha256(raw).hexdigest()


def exposure_check(spec):
    """Combine fresh evidence for one clip without averaging away failed frames."""
    require(isinstance(spec, dict), "Supply a frame description")
    primary = dict(spec)
    others = primary.pop("samples", [])
    require(isinstance(others, list), "Expected additional samples as a list")
    if not others:
        return measure_frame(primary)
    frames = [primary, *others]
    seen = set()
    sources = set()
    for sample in frames:
        require(
            isinstance(sample, dict) and "samples" not in sample,
            "Expected individual frame descriptions",
        )
        frame = sample.get("frame")
        require(
            type(frame) is int and frame >= 0 and frame not in seen,
            "Supply unique clip-relative sample frames",
        )
        seen.add(frame)
        source = Path(label(sample, "tiff")).resolve()
        require(source not in sources, "Use a different TIFF per sample")
        sources.add(source)
        require(
            label(sample, "clip") == label(primary, "clip")
            and label(sample, "anchor") == label(primary, "anchor")
            and sample.get("anchor_pct") == primary.get("anchor_pct"),
            "Use one clip and lighting anchor per check",
        )

    readings = [measure_frame(sample) for sample in frames]
    result = dict(readings[0], samples=[], reasons=[], files={})
    result["decision"] = max(
        (r["decision"] for r in readings), key=("preserve", "review", "hold").index
    )
    residuals = []
    for sample, measured in zip(frames, readings):
        for path, digest in measured["files"].items():
            require(
                result["files"].setdefault(path, digest) == digest,
                "Exposure evidence changed between samples",
            )
        result["reasons"].extend(
            f"frame {sample['frame']}: {r}" for r in measured["reasons"]
        )
        residual = measured["regions"].get("subject", {}).get("residual_pct")
        if residual is not None:
            residuals.append(residual)
        result["samples"].append(dict(frame=sample["frame"], **measured))
    if len(residuals) == len(frames):
        span = max(residuals) - min(residuals)
        result["residual_span_pct"] = span
        if span > 6:
            result["reasons"].append("subject_continuity")
            if result["decision"] == "preserve":
                result["decision"] = "review"
    if "summary" in result:
        result["summary"] = dict(decision=result["decision"], reasons=result["reasons"],
                                 samples=len(readings), source="render_estimate")
    return result


def measure_frame(spec):
    """Keep media imports out of the lightweight journal and offline-only launcher."""
    import subprocess
    import sys
    from importlib.util import find_spec

    require(
        isinstance(spec, dict) and "tiff" in spec,
        "Supply exposure_check with an RGB16 tiff",
    )
    paths = {
        k: str(Path(label(spec, k)).resolve())
        for k in ("tiff", "control", "reference")
        if k in spec
    }
    require(
        all(Path(v).is_file() for v in paths.values()),
        "Expected regular exposure files",
    )
    require(len(set(paths.values())) == len(paths), "Supply separate exposure exports")
    hashes = {v: file_hash(v) for v in paths.values()}
    require(all(hashes.values()), "Missing exposure TIFF")
    cmd = [sys.executable]
    if not all(find_spec(m) for m in ("numpy", "av", "PIL")):
        from onboarding import analysis_cmd

        cmd = analysis_cmd()[:-2]
        cmd[2:2] = ["--offline", "--no-project"]
    script = (
        Path(__file__).resolve().parent
        / "skills/resolve-colorist/scripts/false_color.py"
    )
    proc = subprocess.run(
        [*cmd, str(script), "--check-json"],
        input=json.dumps({**spec, **paths}),
        capture_output=True,
        text=True,
    )
    require(proc.returncode == 0, proc.stderr.strip() or "Exposure analysis failed")
    require(
        all(file_hash(path) == digest for path, digest in hashes.items()),
        "Exposure evidence changed while reading",
    )
    result = json.loads(proc.stdout)
    return dict(result, files=hashes, summary=gi.describe_render(result))


def curve_trial(spec):
    """Two exports share a single description of clip, timing, lighting and regions."""
    require(isinstance(spec, dict), "Supply a curve trial object")
    for key in ("clip", "anchor"):
        label(spec, key)
    require(
        type(spec.get("frame")) is int and spec["frame"] >= 0, "Invalid trial frame"
    )
    require("samples" not in spec, "Compare one paired frame per trial")
    require(spec.get("target") != "frame", "Mark an isolated curve target")
    keys = (
        "clip",
        "frame",
        "anchor",
        "regions",
        "rec709_g24",
        "anchor_pct",
        "offset_pct",
        "silhouette",
    )
    common = {k: spec[k] for k in keys if k in spec}
    exports = []
    for side in ("before", "after"):
        files = spec.get(side)
        require(
            isinstance(files, dict)
            and "tiff" in files
            and set(files) <= {"tiff", "control", "reference"},
            "Supply TIFF exports per side",
        )
        exports.append({**common, **files})
    require(
        Path(label(exports[0], "tiff")).resolve()
        != Path(label(exports[1], "tiff")).resolve(),
        "Use separate trial exports",
    )
    a, b = map(measure_frame, exports)
    require(a["dimensions"] == b["dimensions"], "Match trial dimensions")
    require(not a["files"].keys() & b["files"].keys(), "Use separate trial exports")
    result = gi.compare(spec, a, b)
    result["scope_pair"] = {
        side: dict(waveform=r["scopes"]["waveform_y_pct"],
                   regions={name: {k: v[k] for k in (
                       "parade_rgb_pct", "angle_deg", "mean_vector_radius", "samples")}
                            for name, v in r["scopes"]["regions"].items()})
        for side, r in (("before", a), ("after", b))
    }
    result.update(
        files={**a["files"], **b["files"]}, before=a["summary"], after=b["summary"]
    )
    return result


def record_curve(data, clip):
    trial = data.get("curve_trial")
    goal = label(data, "curve_goal")
    label(data, "curve_reason")
    require((goal != "preserve") == ("curve_trial" in data),
            "Supply a paired trial for a curve or explicitly preserve")
    if "curve_trial" in data:
        require(
            isinstance(trial, dict)
            and trial.get("clip") == clip["id"]
            and trial.get("anchor") == clip["anchor"]
            and type(trial.get("frame")) is int
            and 0 <= trial["frame"] < clip["frames"],
            "Match trial clip, frame and anchor",
        )
        require(
            "curve_goal" not in data or goal == trial.get("goal"),
            "Conflicting curve goals",
        )
        goal = trial.get("goal")
        require(data.get("correction") == "adjusted" and data.get("curve_motion") is True,
                "Check adjusted curve in motion")
        if clip["skin"]:
            skin = label(data, "curve_skin")
            require(isinstance(trial.get("protect"), list) and skin in trial["protect"]
                    and skin != "frame", "Mark protected skin in the trial")
        result = curve_trial(trial)
        require(result["status"] != "hold", "Recheck native curve trial evidence")
        require(not {"target_direction","target_unverified"}.intersection(result["checks"]),
                "Verify intended curve movement")
        if clip["skin"]:
            for side in result["scope_pair"].values():
                patch = side["regions"][skin]
                require(patch["angle_deg"] is not None and patch["samples"] >= 32,
                        "Resample protected skin")
            require(not any(reason.startswith(skin + ":") for reason in result["checks"]),
                    "Rework curve to protect skin")
        if result["status"] == "review":
            label(data, "curve_review")
        data["curve_result"] = result
    data["curve_plan"] = gi.plan(goal)


def latest(clip, key):
    for stage in reversed(STAGES):
        row = clip["passes"].get(stage, {})
        if key in row:
            return row[key]


def verify_exposure(row, clip):
    if "exposure_exception" in row:
        require("exposure_check" not in row, "Do not override an exposure check")
        label(row, "exposure_exception")
        row["exposure_result"] = {"decision": "scope_only"}
        return
    spec = row.get("exposure_check")
    require(
        isinstance(spec, dict), "Supply exposure_check or explain exposure_exception"
    )
    require(
        type(spec.get("frame")) is int
        and (spec.get("clip"), spec["frame"], spec.get("anchor"))
        == (clip["id"], row["frame"], clip["anchor"]),
        "Check exposure clip, frame and lighting anchor",
    )
    samples = spec.get("samples", [])
    require(
        isinstance(samples, list)
        and all(
            isinstance(sample, dict)
            and type(sample.get("frame")) is int
            and 0 <= sample["frame"] < clip["frames"]
            for sample in samples
        ),
        "Exposure sample outside clip",
    )
    result = exposure_check(spec)
    require(result["decision"] != "hold", "Native mismatch. Recheck the RGB16 exports")
    if result["decision"] == "review":
        require(
            "exposure_review" in row,
            "Record exposure_review for " + ", ".join(result["reasons"]),
        )
        label(row, "exposure_review")
    row["exposure_result"] = result


def stale(state):
    cache = {}
    bad = {}
    for c in state["clips"].values():
        for stage in ("exposure", "match", "look", "post"):
            if stage not in c["passes"]:
                continue
            record = c["passes"][stage]
            files = dict(record.get("exposure_result", {}).get("files", {}))
            files.update(record.get("curve_result", {}).get("files", {}))
            if stage in ("match", "post"):
                files[record["report"]] = record["sha256"]
            for filename, digest in files.items():
                if filename not in cache:
                    cache[filename] = file_hash(filename)
                if cache[filename] != digest:
                    bad[c["id"]] = stage
                    break
            if c["id"] in bad:
                break
    return bad


def waiting(c, clips):
    stage = current(c)
    if stage in ("rough", "post") and c["id"] != c["anchor"]:
        if stage not in clips[c["anchor"]]["passes"]:
            return stage + " anchor " + c["anchor"]
    if stage == "match":
        if not all("skin" in x["passes"] for x in clips.values()):
            return "finish subject checks before batch matching"
        if c["id"] != c["anchor"] and "match" not in clips[c["anchor"]]["passes"]:
            return "match anchor " + c["anchor"]
    if stage in ("look", "post"):
        needed = {"look": "technical", "post": "look"}[stage]
        if not all(needed in x["passes"] for x in clips.values()):
            return "waiting for all clips at " + needed
    if stage == "qc" and not all("post" in x["passes"] for x in clips.values()):
        return "waiting for all post-look checks"
    return ""


def file_hash(path):
    try:
        with Path(path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError:
        return None


def dashboard(state):
    clips = state["clips"]
    bad = stale(state)
    seq = state.get("sequence")
    if seq and state.get("picture_lock") and (
        not seq.get("continuity") or file_hash(seq["reference"]) != seq["continuity"]["source_hash"]
    ):
        bad.update({k: "post" for k in clips})
    if (
        state["sequence"]
        and file_hash(state["sequence"]["proof"]) != state["sequence"]["sha256"]
    ):
        bad = {k: bad.get(k, "post") for k in clips}
    rows = []
    for c in clips.values():
        why = (
            "changed proof: reset " + bad[c["id"]]
            if c["id"] in bad
            else c["hold"] or waiting(c, clips)
        )
        rows.append(
            dict(
                id=c["id"],
                group=c["group"],
                anchor=c["anchor"],
                stage=current(c),
                guidance=direction.GUIDANCE.get(current(c)),
                direction=next((r["direction"] for r in reversed(list(c["passes"].values()))
                                if "direction" in r), None) if c["id"] not in bad else None,
                verified=list(c["passes"]) if c["id"] not in bad else [],
                corrections={
                    stage: r["correction"]
                    for stage, r in c["passes"].items()
                    if "correction" in r
                },
                exposure_checks={
                    stage: r["exposure_result"]["decision"]
                    for stage, r in c["passes"].items()
                    if "exposure_result" in r
                },
                scope_review=latest(c,"scope_review") if c["id"] not in bad else None,
                curve_goal=latest(c,"curve_goal") if c["id"] not in bad else None,
                curve_plan=latest(c,"curve_plan") if c["id"] not in bad else None,
                curve_trial=latest(c,"curve_result") if c["id"] not in bad else None,
                blocked_by=why,
            )
        )
    eligible = [r for r in rows if not r["blocked_by"] and r["stage"] != "complete"]
    ready = bool(
        state["sequence"]
        and not bad
        and all(r["stage"] == "complete" and not r["blocked_by"] for r in rows)
    )
    step = (
        "init"
        if not rows
        else "ready"
        if ready
        else "sequence"
        if all(r["stage"] == "complete" for r in rows) and not bad
        else "blocked"
    )
    nxt = dict(stage=step)
    if eligible and not bad:
        r = min(eligible, key=lambda r: STAGES.index(r["stage"]))
        nxt = dict(clip=r["id"], stage=r["stage"])
    return dict(
        revision=state["revision"],
        version=state["version"],
        ready=ready,
        next=nxt,
        total=len(rows),
        pending=sum(r["stage"] != "complete" and not r["blocked_by"] for r in rows),
        completed=sum(r["stage"] == "complete" and not r["blocked_by"] for r in rows),
        blocked=sum(bool(r["blocked_by"]) for r in rows),
        verified=dict(
            Counter(
                s for c in clips.values() for s in c["passes"] if c["id"] not in bad
            )
        ),
        clips=rows,
    )


def editorial_lock(run, clips):
    if not run.state.exists():
        return None
    journal = json.loads(run.state.read_text())
    if not journal.get("editorial"):
        return None
    from story_cut import picture, verify
    story = journal["story"]
    verify(story, picture(story))
    expected = [(s["id"], s["out"] - s["in"]) for s in story["shots"]]
    require([(k, v["frames"]) for k, v in clips.items()] == expected,
            "Match the locked shot IDs, order and frame counts")
    return fingerprint([story, journal.get("transition_plan")])


def locked(run):
    state = load(run)[1]
    if state["clips"]:
        require(state.get("picture_lock") == editorial_lock(run, state["clips"]),
                "Changed picture or transitions. Rebuild color evidence")
    return state


def require_reference(state, report):
    require(all(c["passes"]["post"].get("reference_sha256") == report["source_hash"]
                for c in state["clips"].values()), "Rebuild look batch with the approved reference")


def continuity(run, state, row):
    from color_consistency import audit
    journal = json.loads(run.state.read_text())
    require(state.get("picture_lock") == editorial_lock(run, state["clips"]), "Stale grade")
    story = journal["story"]
    fps = story["spec"].get("music", {}).get("fps", story["fps"])
    reference = Path(label(row, "reference")).resolve()
    row["reference"] = str(reference)
    intent = row.get("intent", {})
    require(set(intent) <= set(state["clips"]), "Unknown color intent clip")
    return audit(reference, label(row, "proof"), list(state["clips"].values()),
                 fps=fps, look=label(row, "look"), intent=intent,
                 plan=journal.get("transition_plan"), aligned=row.get("aligned") is True)


def status(run):
    return dashboard(locked(run))


def summary(run):
    view = status(run)
    rows = view.pop("clips")
    view["attention"] = [r["id"] for r in rows if r["blocked_by"]][:5]
    return view


def require_ready(run):
    require(
        status(run)["ready"],
        "Color evidence missing or stale. Run PROJECT color status",
    )


def reset(c, stage, clips, shared):
    require(
        stage in STAGES and (stage in c["passes"] or stage == current(c)),
        "Reset an existing or current stage",
    )
    require(
        not shared or stage in ("camera", "cst"),
        "Shared reset applies to camera transforms",
    )
    targets = [
        x for x in clips.values() if x == c or shared and x["camera"] == c["camera"]
    ]
    anchors = {x["id"] for x in targets if x["id"] == x["anchor"]}
    for x in clips.values():
        if x in targets:
            first = stage
        elif x["anchor"] in anchors and STAGES.index(stage) <= STAGES.index("match"):
            first = "rough" if STAGES.index(stage) <= STAGES.index("rough") else "match"
        elif x["anchor"] in anchors and stage in ("look", "post"):
            first = "post"
        else:
            continue
        for s in STAGES[STAGES.index(first) :]:
            x["passes"].pop(s, None)
        if current(x) == first:
            x["hold"] = None


def record(state, data):
    require("exposure_result" not in data, "Exposure results must be measured")
    require(not {"scope_review", "curve_plan", "curve_result"} & data.keys(),
            "Review results must be computed")
    require(data.get("stage") == "look" or not {"curve_goal","curve_trial"} & data.keys(),
            "Record creative curve trials at look")
    clips = state["clips"]
    c = clips[label(data, "clip")]
    stage = label(data, "stage")
    require(stage == current(c) and stage in STAGES, "Expected " + current(c))
    blocker = waiting(c, clips)
    require(not blocker, blocker)
    actor = label(data, "actor")
    require(
        (actor.casefold() != state["operator"].casefold()) == (stage == "qc"),
        "Require the operator for grading and a different reviewer for QC",
    )
    if data.get("verdict") == "hold":
        c["hold"] = data["note"]
        return
    require(data.get("verdict") == "pass", "Require pass or hold")
    if stage in ("cst", "rough", "balance", "exposure", "skin", "look"):
        require(
            data.get("correction") in ("adjusted", "preserved"),
            "Record adjusted or preserved and explain why",
        )
    if stage == "balance" and data.get("rgb") is None:
        require(
            data["correction"] == "preserved",
            "Never change global WB without a credible neutral",
        )
    if stage == "technical":
        require("saturation" in c["passes"]["skin"].get("direction", {}),
                "Reset skin and verify saturation and window decisions")
        require(
            all(
                data.get(k) is True
                for k in (
                    "balance_verified",
                    "exposure_verified",
                    "subject_verified",
                    "match_verified",
                )
            ),
            "Technical signoff incomplete",
        )
    if stage == "camera":
        label(data, "profile")
        label(data, "transform")
    if stage in ("match", "post"):
        if stage == "match":
            require(data.get("anchor") == c["anchor"], "Wrong lighting anchor")
        path = Path(label(data, "report")).resolve()
        data["report"] = str(path)
        data["sha256"] = proof(
            path, "match" if stage == "match" else "look", clips, data
        )
    if stage in MEASURED:
        validate_scope(data, c)
    require("direction" not in data, "Direction must be computed")
    if "creative_trials" in data:
        require(stage == "look", "Creative comparison belongs at look")
        trials = data["creative_trials"]
        data["direction"] = color_trials.compare(
            trials, c["skin"], creative=True, linear=data.get("linear"), scans=data.get("channel_scans"),
            clip=c["id"], frames=c["frames"])
        choice = label(data, "creative_choice")
        require(choice in trials and choice not in data["direction"]["blocked"],
                "Unsafe creative balance")
        require(type(trials[choice]["frame"]) is int and 0 <= trials[choice]["frame"] < c["frames"],
                "Invalid creative trial frame")
        if choice == "linear_gain":
            color_trials.linear_gain(data.get("linear"), c["id"], c["frames"])
        if choice != "preserve":
            require(data.get("correction") == "adjusted", "Record creative adjustment")
        balance = c["passes"]["balance"].get("direction", {})
        require("control" in balance, "Reset balance and verify the technical decision")
        data["direction"].update(technical_wb=balance["control"], creative_choice=choice)
    if stage in direction.GUIDANCE:
        data["direction"] = direction.review(data, c, clips)
    if stage in ("exposure", "post"):
        verify_exposure(data, c)
    if stage in MEASURED:
        if "lighting_intent" in data:
            label(data, "lighting_intent")
        prior = next((c["passes"][s] for s in reversed(MEASURED) if s in c["passes"]), None)
        data["scope_review"] = gi.interpret(data, prior)
    if stage == "look":
        record_curve(data, c)
    if stage == "qc":
        require(
            all(data.get(k) is True for k in ("motion", "detail", "continuity")),
            "QC incomplete",
        )
    c["hold"] = None
    c["passes"][stage] = data


def sequence(state, row):
    clips = state["clips"]
    require(
        all(current(c) == "complete" for c in clips.values()),
        "Independent QC incomplete",
    )
    require(row.get("order") == list(clips), "Timeline order mismatch")
    end = 0
    cuts = []
    for c in clips.values():
        end += c["frames"]
        cuts.append(end)
    require(
        row.get("frames") == end and row.get("cuts") == cuts[:-1],
        "Check all frames and cut boundaries",
    )
    require(
        label(row, "actor").casefold() != state["operator"].casefold(),
        "Independent playback review required",
    )
    require(
        row.get("verdict") == "pass"
        and all(row.get(k) is True for k in ("returns", "playback", "reload")),
        "Verify playback, returning scenes and reload",
    )
    row["proof"] = str(Path(label(row, "proof")).resolve())
    digest = file_hash(row["proof"])
    require(
        digest
        and all(c["passes"]["post"]["render_sha256"] == digest for c in clips.values()),
        "Playback file differs from reviewed look. Reset affected post stages.",
    )
    row["sha256"] = digest
    state["sequence"] = row


def update(run, action, data, version, revision=None):
    require(
        action in ACTIONS[:-1] and isinstance(data, dict),
        "Expected color action and JSON object",
    )
    if action == "init":
        run.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (run.dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path, state, phase = load(run)
        require(
            phase == "finish",
            "Record grade evidence during finish or in a standalone project",
        )
        require(
            (revision is None or revision == state["revision"])
            and version == state["version"],
            "Stale color checkpoint",
        )
        row = dict(data)
        if action == "init":
            require(not state["clips"], "Already initialized")
            state.update(
                clips=inventory(row),
                operator=label(row, "operator"),
                timeline=label(row, "timeline"),
            )
            state["picture_lock"] = editorial_lock(run, state["clips"])
        else:
            require(state["clips"], "Initialize color inventory first")
            label(row, "note")
            if action == "reset":
                reset(
                    state["clips"][label(row, "clip")],
                    label(row, "stage"),
                    state["clips"],
                    row.get("shared", False),
                )
                state["sequence"] = None
            else:
                require(not stale(state), "Reset changed batch proofs first")
                if action == "record":
                    record(state, row)
                else:
                    sequence(state, row)
                    if state.get("picture_lock"):
                        report = continuity(run, state, row)
                        require(report["passed"] and report["proof_hash"] == row["sha256"],
                                "Review color continuity with color compare before approval")
                        require_reference(state, report)
                        flagged = [str(c["frame"]) for c in report["cuts"] if c["review"]]
                        for frame in flagged:
                            label(row.get("cut_reviews", {}), frame)
                        row["continuity"] = report
        state["version"] += 1
        state["history"].append(dict(action=action, data=row))
        with tempfile.NamedTemporaryFile("w", dir=run.dir, delete=False) as f:
            try:
                json.dump(state, f, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
                os.replace(f.name, path)
            finally:
                Path(f.name).unlink(missing_ok=True)
        return dashboard(state)


def command(run, args):
    if args.operation == "curves":
        return gi.RECIPES
    if args.operation == "trial":
        require(args.file is not None, "Supply curve trial JSON")
        return curve_trial(json.loads(args.file.read_text()))
    if args.operation == "compare":
        require(args.file is not None, "Supply comparison JSON")
        state = locked(run)
        require(state.get("picture_lock"), "Initialize editorial color inventory")
        return continuity(run, state, json.loads(args.file.read_text()))
    if args.operation == "check":
        require(args.file is not None, "Supply an RGB16 exposure check JSON file")
        return exposure_check(json.loads(args.file.read_text()))
    if args.operation == "status":
        return status(run)
    if args.file is None or not args.at:
        raise ValueError(
            "Supply a JSON file and --at REVISION:VERSION from color status"
        )
    rev, version = args.at.split(":")
    return update(
        run, args.operation, json.loads(args.file.read_text()), int(version), rev
    )
