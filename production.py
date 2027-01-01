"""Director-only production requirements and journal recovery. No host access."""

import fcntl
import hashlib
import json
import re
import time
from fractions import Fraction
from pathlib import Path

from travel_agent import save

TAGS = ("colorspace", "color_range", "color_primaries", "color_trc")


def propose(brief):
    text = brief.casefold()
    music = next(
        (k for k in ("music-led", "locked", "original") if k in text), "location"
    )
    sound = bool(re.search(r"sound design|sfx", text))
    transitions = "transition" in text
    edit = (
        bool(re.search(r"\b(edit|deliver|render|export|make|create)\b", text))
        and "plan only" not in text
    )
    size = re.search(r"(\d{2,5})\s*[x×]\s*(\d{2,5})", text)
    w, h = (
        map(int, size.groups())
        if size
        else (3840, 2160)
        if "uhd" in text
        else (1280, 720)
        if "720p" in text
        else (1920, 1080)
        if "1080p" in text
        else (None, None)
    )
    rate = re.search(r"([0-9./]+)\s*fps", text)
    roles = [role for role in ("master", "preview", "study") if role in text] or [
        "preview"
    ]
    return dict(
        scope="edit" if edit else "plan",
        edition=next(
            (
                e
                for e in ("portable", "free", "studio")
                if re.search(r"\b" + e + r"\b", text)
            ),
            "auto",
        ),
        live=False,
        editorial=edit or sound or transitions or music != "location",
        music=music,
        sound_design=sound,
        transitions=transitions,
        sources=[],
        rights=None,
        targets=[
            dict(
                role=r,
                width=w,
                height=h,
                aspect=str(Fraction(w, h)) if w and h else None,
                fps=rate[1] if rate else None,
                frames=None,
                codec=None,
                layout="stereo",
                sample_rate=48000,
                **dict.fromkeys(TAGS),
            )
            for r in roles
        ],
    )


def validate_targets(targets):
    if not isinstance(targets, list) or not targets:
        raise ValueError("Declare output targets")
    roles = set()
    for t in targets:
        if (
            not isinstance(t, dict)
            or t.get("role") not in ("preview", "master", "study")
            or t["role"] in roles
        ):
            raise ValueError("Choose distinct output roles")
        roles.add(t["role"])
        if (
            any(
                type(t.get(k)) is not int or t[k] <= 0
                for k in ("width", "height", "frames")
            )
            or any(type(t.get(k)) is not int or t[k] < 0 for k in TAGS)
            or not isinstance(t.get("codec"), str)
            or not t["codec"].strip()
            or (t.get("layout"), t.get("sample_rate"))
            not in [("stereo", 48000), ("silent", 0)]
        ):
            raise ValueError(
                "Complete dimensions, frames, color tags, codec and audio layout"
            )
        try:
            if not (0 < Fraction(t["aspect"]) and 1 <= Fraction(t["fps"]) <= 120):
                raise ValueError
        except (ValueError, TypeError, KeyError, ZeroDivisionError) as e:
            raise ValueError("Specify aspect and fps as positive ratios") from e


def contract(data, editorial):
    if (
        data.get("live")
        or data.get("rights") not in ("private", "cleared")
        or not isinstance(data.get("sources"), list)
        or not data["sources"]
        or (data.get("transitions") and not editorial)
    ):
        raise ValueError("Confirm sources, rights and editorial needs offline")
    validate_targets(data.get("targets"))
    return dict(
        sources=[str(Path(p).resolve(strict=True)) for p in data["sources"]],
        rights=data["rights"],
        targets=data["targets"],
        transitions=bool(data.get("transitions")),
    )


def check_story(spec, story):
    roots = list(map(Path, spec["sources"]))
    for shot in story["shots"]:
        if not any(Path(shot["path"]).resolve().is_relative_to(r) for r in roots):
            raise ValueError("Picture outside confirmed sources")
    if any(
        t["frames"] != story["frames"] or Fraction(t["fps"]) != Fraction(story["fps"])
        for t in spec["targets"]
    ):
        raise ValueError("Picture differs from output clock")


def adaptive(folder):
    from resolve_workflow import dashboard

    view = dashboard(folder)
    return dict(
        verified=view["verified"],
        pending=[k for k, v in view["batches"].items() if v["phase"] != "verified"],
    )


def gate(folder):
    if adaptive(folder)["pending"]:
        raise ValueError("Inspect and verify or reconcile the pending batch first")
    if (folder / "recovering.json").exists():
        raise ValueError("Resume the interrupted recovery first")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def recover(run, target, note, checkpoint):
    """Write intent first. A restart can finish archiving without replaying edits."""
    with (run.dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        s = read(run.state)
        marker = run.dir / "recovering.json"
        intent = dict(target=target, note=note, checkpoint=checkpoint)
        if marker.exists():
            if read(marker) != intent:
                raise ValueError("Resume the recorded recovery")
            if (
                len(s["log"]) == checkpoint + 1
                and s["log"][-1].get("recovery") == intent
            ):
                marker.unlink()
                return
        if (
            len(s["log"]) != checkpoint
            or not note.strip()
            or s["phase"] not in ("deliver", "review", "finish")
            or target not in ("review", "finish", "edit")
            or (s["phase"] == "finish" and target == "review")
            or (target == "edit" and s["revision"] >= 2)
            or adaptive(run.dir)["pending"]
        ):
            raise ValueError(
                "Check phase, revision limit, pending batch and checkpoint"
            )
        folder = run.dir / "history" / str(checkpoint)
        folder.mkdir(parents=True, exist_ok=True)
        save(marker, intent)
        save(folder / "journal.json", s)
        parts = ["av", "screen", "critic", "playback"]
        if target != "review":
            parts.append("color")
            for k in (
                "sound_manifest",
                "sound_hash",
                "transition_controls",
                "clean_sound",
            ):
                s.pop(k, None)
        for name in parts:
            path = run.dir / f"{name}-{s['revision']}.json"
            if path.exists():
                path.rename(folder / path.name)
        s["log"].append(
            dict(
                phase=s["phase"],
                decision="recover",
                evidence=note,
                recovery=intent,
                at=time.time(),
            )
        )
        if target == "edit":
            s.pop("transition_plan", None)
            s["revision"] += 1
            if s.get("music"):
                target = "shape"
        s["phase"] = target
        save(run.state, s)
        marker.unlink()


def status(run, queue=None):
    """Read-only director view. Never forward this to a blind reviewer."""
    import color_pipeline
    from independent_critic import ledger, relocate
    from task_intake import CAPACITY
    from task_queue import OFFLINE_LIMIT, Queue
    from travel_agent import PHASES

    s = read(run.state)
    phase = s["phase"]
    rev = s["revision"]
    story = s.get("story")
    view = (queue or Queue()).dashboard(run.dir.name)
    batch = adaptive(run.dir)
    open_issues = {k: relocate(v, story) for k, v in ledger(run)["open"].items()}
    stages = {k: "pending" for k in PHASES}
    for item in s["log"]:
        if item.get("recovery") or item.get("decision") in ("stop", "revise"):
            continue
        stages[item["phase"]] = "recorded"
    if phase in PHASES:
        for name in list(PHASES)[list(PHASES).index(phase) :]:
            stages[name] = "pending"
    outputs = []
    delivery = "pending"
    blockers = []
    if batch["pending"]:
        blockers.append("Inspect and reconcile pending batches")
    marker = run.dir / "recovering.json"
    if marker.exists():
        blockers.append(
            "Resume recovery at checkpoint " + str(read(marker)["checkpoint"])
        )
    if open_issues:
        blockers.append("Recheck outstanding objections")
    if s["scope"] == "plan":
        for k in ("edit", "finish", "review", "deliver"):
            stages[k] = "waived"
        delivery = "waived"
    elif phase in ("finish", "review", "deliver", "done", "blocked"):
        try:
            color = color_pipeline.summary(run)
            stages["finish"] = "verified" if color["ready"] else "partial"
            if not color["ready"]:
                blockers.append("Color needs " + str(color["next"]))
        except (ValueError, OSError) as e:
            stages["finish"] = "stale"
            blockers.append(str(e))
        if phase in ("review", "deliver", "done", "blocked"):
            try:
                run.verify_review(rev)
                stages["review"] = "verified"
            except (OSError, ValueError, KeyError) as e:
                stages["review"] = "partial" if phase == "review" else "stale"
                blockers.append(str(e))
        if phase == "done":
            try:
                outputs = read(run.dir / f"playback-{rev}.json")
                if not outputs or any(
                    digest(o["file"]) != o["sha256"] for o in outputs
                ):
                    blockers.append("Output bytes changed")
            except OSError:
                blockers.append("Missing playback evidence or file")
            delivery = stages["deliver"] = "stale" if blockers else "verified"
    if phase == "review" and not marker.exists():
        from creative_review import reading_path
        from independent_critic import assignment

        if (run.dir / f"screen-{rev}.json").exists():
            panel = assignment(run, rev)
            pending = sum(
                not reading_path(run.dir, panel, a["reviewer"]).exists()
                for a in panel["assignments"]
            )
            if pending:
                blockers.append(
                    f"Reserve {pending} blind readings through queue auto before Qwen"
                )
    if phase == "blocked":
        blockers.append("Director decision required")
    tasks = [
        {
            k: t[k]
            for k in ("id", "state", "role", "resources", "deps", "blocked_by", "auto")
        }
        for t in view["tasks"]
        if t["state"] != "done"
    ]
    now = time.time()
    last = s["log"][-1].get("at") if s["log"] else s.get("started")
    latest = run.dir / f"production-{rev}.json"
    study = read(latest) if latest.exists() else {}
    if study and (
        study["checkpoint"] != len(s["log"])
        or any(
            not Path(f).is_file() or digest(f) != v
            for f, v in study.get("files", {}).items()
        )
    ):
        study["status"] = "stale"
    if study.get("status") == "blocked" and phase not in ("done", "blocked"):
        if study.get("error"):
            blockers.append(study["error"])
        for name, passed in study.get("av", {}).items():
            if not passed:
                blockers.append(f"Inspect {name} against the current proof")
        for issue in study.get("issues", []):
            blockers.append(
                f"Check {issue['kind']} on {issue['clip']} at frame {issue['start']}"
            )
    required = s.get("contract", {})
    editorial = s.get("editorial")
    active = s["scope"] == "edit"
    requirements = dict(
        P1=stages["shape"] if editorial else "waived",
        P2=stages["spot"] if s.get("music") else "waived",
        P3=stages["finish"]
        if s.get("sound_design") or s.get("sound_manifest")
        else "waived",
        P4=stages["edit"]
        if required.get("transitions") or s.get("transition_plan")
        else "waived",
        P5=stages["finish"],
        P6=stages["review"],
    )
    if story and story["spec"]["revision"] == rev and editorial:
        from story_cut import picture, verify

        try:
            verify(story, picture(story))
            requirements["P1"] = "verified"
        except (OSError, ValueError) as error:
            requirements["P1"] = "stale"
            blockers.append(str(error))
    if active:
        for key, field in (("P2", "music"), ("P3", "design"), ("P4", "transitions")):
            if requirements[key] == "waived":
                continue
            if stages["review"] == "verified":
                requirements[key] = "verified"
            elif study.get("status") != "stale" and field in study.get("av", {}):
                requirements[key] = "partial" if study["av"][field] else "blocked"
            elif requirements[key] == "verified":
                requirements[key] = "recorded"
    if (
        study.get("status") == "blocked"
        and study.get("issues")
        and stages["finish"] != "verified"
    ):
        requirements["P5"] = "blocked"
    if blockers and delivery == "verified":
        delivery = stages["deliver"] = "stale"
    return dict(
        requirements=requirements,
        phase=phase,
        revision=rev,
        checkpoint=len(s["log"]),
        edition=s.get("edition"),
        contract=s.get("contract"),
        stages=stages,
        delivery=delivery,
        outputs=outputs,
        blocked=blockers,
        next=blockers[0] if blockers else PHASES.get(phase, ("", "Report results"))[1],
        open=open_issues,
        adaptive=batch,
        paused=view["paused"],
        owners=view["owners"],
        tasks=tasks,
        capacity=dict(CAPACITY, offline=OFFLINE_LIMIT),
        runnable=[
            t["id"]
            for t in tasks
            if t["state"] == "queued" and t["auto"] and not t["blocked_by"]
        ],
        seconds_since_checkpoint=round(now - last, 2) if last else None,
        elapsed_s=round((last if phase == "done" and last else now) - s["started"], 2)
        if "started" in s
        else None,
        study=study,
    )


def coordinate(run, spec, queue=None, *, fresh=False):
    """Reserve offline capacity. No claims on Resolve or human review work."""
    from production_checks import check
    from resource_manager import keep_alive
    from task_queue import Queue

    q = queue or Queue()
    journal = read(run.state)
    gate(run.dir)
    task = q.add(
        run.dir.name,
        "Check production media diagnostics",
        role="technical",
        resources=("media",),
    )
    job = q.claim("production", task=task, project=run.dir.name)
    if not job:
        raise ValueError(
            "Check offline capacity and expired claims in production status"
        )
    start = time.monotonic()
    try:
        with keep_alive(q, job) as heartbeat:
            try:
                report = check(run, journal, spec, heartbeat, fresh)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                heartbeat()
                with (run.dir / ".lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    if read(run.state) == journal:
                        save(
                            run.dir / f"production-{journal['revision']}.json",
                            dict(
                                status="blocked",
                                error=str(exc),
                                checkpoint=len(journal["log"]),
                                elapsed_s=round(time.monotonic() - start, 3),
                            ),
                        )
                raise
            with (run.dir / ".lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                gate(run.dir)
                if read(run.state) != journal:
                    raise ValueError("Journal changed during checks")
                heartbeat()
                report.update(
                    phase=journal["phase"],
                    revision=journal["revision"],
                    checkpoint=len(journal["log"]),
                    elapsed_s=round(time.monotonic() - start, 3),
                    wait_s=round(job["heartbeat"] - job["created"], 3),
                )
                save(
                    run.dir / "diagnostics" / f"run-{job['id']}-{time.time_ns()}.json",
                    report,
                )
                save(run.dir / f"production-{journal['revision']}.json", report)
        q.finish(task, job["token"], "Private diagnostics recorded. Signoff separate.")
        return report
    except Exception:
        q.finish(
            task, job["token"], "Offline checks interrupted or rejected", failed=True
        )
        raise
