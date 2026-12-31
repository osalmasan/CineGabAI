"""Versioned, offline color evidence for a locked sequence. Never connects to an editor."""

from collections import Counter
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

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


def stale(state):
    cache = {}
    bad = {}
    for c in state["clips"].values():
        for stage in ("match", "post"):
            if stage not in c["passes"]:
                continue
            record = c["passes"][stage]
            path = record["report"]
            if path not in cache:
                try:
                    cache[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
                except OSError:
                    cache[path] = None
            if cache[path] != record["sha256"]:
                bad[c["id"]] = stage
                break
    return bad


def waiting(c, clips):
    stage = current(c)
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
                verified=list(c["passes"]) if c["id"] not in bad else [],
                corrections={
                    stage: r["correction"]
                    for stage, r in c["passes"].items()
                    if "correction" in r
                },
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


def status(run):
    return dashboard(load(run)[1])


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
            first = "match"
        else:
            continue
        for s in STAGES[STAGES.index(first) :]:
            x["passes"].pop(s, None)
        if current(x) == first:
            x["hold"] = None


def record(state, data):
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
