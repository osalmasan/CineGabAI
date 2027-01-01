"""Private, revision-bound evidence for an independent reviewer."""

import fcntl
import hashlib
import itertools
import json
import secrets
from fractions import Fraction
from pathlib import Path

import creative_review as cr
import skin_review
from grounding import PROMPT, coverage, describe
from travel_agent import save


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_identity(model):
    """Pin a local MLX directory by its complete contents, without loading it."""
    if model == "qwen":
        from qwen_model import REVISION

        return REVISION
    folder = Path(model)
    check(
        folder.is_absolute()
        and (folder / "config.json").is_file()
        and any(folder.glob("*.safetensors")),
        "Expected an absolute local MLX folder",
    )
    sha = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        check(not path.is_symlink(), "Use a self-contained checkpoint")
        if path.is_file():
            with path.open("rb") as stream:
                sha.update(str(path.relative_to(folder)).encode() + b"\0")
                sha.update(hashlib.file_digest(stream, "sha256").digest())
    return sha.hexdigest()


def observe(report, model):
    import io

    import av
    from PIL import ImageOps

    from qwen_review import infer

    fps = Fraction(report["fps"])
    n = report["frames"]
    edges = sorted({0, *report["cuts"], n})
    windows = []
    for a, b in itertools.pairwise(edges):
        step = max(1, round(3 * fps))
        for start in range(a, b, step):
            end = min(start + step, b)
            hit = min(report["hits"], key=lambda i: abs(i - start), default=None)
            levels = report["rms_db"][start:end]
            windows.append(
                {
                    "start": start,
                    "end": end,
                    "seconds": round(float(start / fps), 5),
                    "samples": [start, (start + end - 1) // 2, end - 1],
                    "cut": start in report["cuts"],
                    "nearest_hit_offset_frames": None if hit is None else hit - start,
                    "rms_db_range": [min(levels), max(levels)],
                }
            )
    import numpy as np

    # One frame per model input. Never ask a model to count across a montage.
    indices = sorted({t for row in windows for t in row["samples"]})
    answers = {}
    luma = {}
    with av.open(report["file"]) as video:
        frames = video.decode(video=0)
        index = -1
        for start in range(0, len(indices), 48):
            batch = indices[start : start + 48]
            images = []
            for target in batch:
                while index < target:
                    frame = next(frames, None)
                    check(frame is not None, "Incomplete visual decode")
                    index += 1
                thumb = ImageOps.contain(frame.to_image(), (448, 448))
                luma[target] = np.asarray(
                    thumb.convert("L").resize((96, 96)), dtype=float
                )
                out = io.BytesIO()
                thumb.save(out, format="PNG")
                images.append(out.getvalue())
            texts, _ = infer(
                images, PROMPT, folder=None if model == "qwen" else Path(model)
            )
            check(
                isinstance(texts, list) and len(texts) == len(batch),
                "Incomplete model response",
            )
            answers.update(zip(batch, texts, strict=True))
        check(next(frames, None) is None, "Unexpected extra frames")
    for row in windows:
        times = row["samples"]
        deltas = [
            round(float(np.abs(luma[b] - luma[a]).mean()), 3)
            for a, b in itertools.pairwise(times)
        ]
        row.update(describe(times, [answers[t] for t in times], deltas))
    keys = ("sha256", "frames", "fps", "quiet", "still", "sound", "hits", "accented")
    return dict({k: report[k] for k in keys}, windows=windows)


def current(run):
    state = json.loads(run.state.read_text())
    check(state["phase"] == "review", "Use critic at review")
    return state["revision"]


def screen(run, names):
    with (run.dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rev = current(run)
        reports = json.loads((run.dir / run.verify_scan(rev)).read_text())
        check(not any(r.get("picture_only") for r in reports), "Stereo scan required")
        batch = cr.assign(reports, names)
        save(run.dir / f"screen-{rev}.json", batch)
        save(run.dir / f"assignment-{batch['id']}.json", batch)
        return batch


def assignment(run, rev):
    path = run.dir / f"screen-{rev}.json"
    check(path.is_file(), "Issue a blind screen assignment first")
    return json.loads(path.read_text())


def reading(run, row):
    with (run.dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rev = current(run)
        return cr.lock(run.dir, assignment(run, rev), row)


def panel(run, rev, reports):
    batch = assignment(run, rev)
    check(
        batch["sizes"] == {r["sha256"]: r["frames"] for r in reports}
        and len(reports) == len(batch["sizes"]),
        "New screening required",
    )
    records = cr.readings(run.dir, batch)
    return dict(
        batch=batch["id"],
        reviewers={n: cr.digest(r) for n, r in records.items()},
        eligible=cr.eligible(records),
    )


def ledger(run):
    path = run.dir / "review-history.json"
    return (
        json.loads(path.read_text())
        if path.exists()
        else dict(open={}, votes={}, closed=[])
    )


def location(story, t):
    for s in (story or {}).get("shots", []):
        if s["record"] <= t < s["record"] + s["out"] - s["in"]:
            return dict(shot=s["id"], source=s["in"] + t - s["record"])
    return None


def relocate(issue, story):
    loc = issue.get("location")
    if loc:
        for shot in (story or {}).get("shots", []):
            if shot["id"] == loc["shot"] and shot["in"] <= loc["source"] < shot["out"]:
                return shot["record"] + loc["source"] - shot["in"]
    return None


def prepare(run, model="qwen", pin=None, color_sources=None):
    rev = current(run)
    scan = run.dir / run.verify_scan(rev)
    identity = digest(scan)
    reports = json.loads(scan.read_text())
    check(not any(r.get("picture_only") for r in reports), "Stereo scan required")
    viewers = panel(run, rev, reports)
    fingerprint = model_identity(model)
    if model != "qwen":
        check(pin == fingerprint, "Supply the trusted local model fingerprint")
    from critic_evidence import compare_source, measure

    if color_sources is not None:
        check(len(color_sources) == len(reports), "Supply one color source per proof")
    proofs = []
    for index, report in enumerate(reports):
        lock = None
        detected = report
        if json.loads(run.state.read_text()).get("editorial"):
            from color_pipeline import locked
            from grade_acceptance import boundaries

            grade = locked(run)["sequence"]["continuity"]
            if grade["proof_hash"] == report["sha256"]:
                lock = grade
                report = dict(report, cuts=boundaries(report, lock))
        proof = observe(report, model)
        metrics = measure(
            report, model, samples={t for w in proof["windows"] for t in w["samples"]}
        )
        metrics["coverage"] = coverage(
            proof["windows"],
            metrics["faces"],
            metrics["bodies"],
            metrics["unavailable"],
            metrics["small_faces"],
            metrics["hands"],
        )
        if lock is not None:
            metrics["continuity"] = {
                key: grade[key]
                for key in ("frames", "compared", "gaps", "cuts", "proof_hash")
            }
            metrics["continuity"]["issues"] = [
                {key: issue[key] for key in ("kind", "start", "end")}
                for issue in grade.get("issues", [])
                if issue.get("kind") == "unverified skin"
            ]
        if color_sources is not None:
            metrics["source_color"] = compare_source(
                detected, color_sources[index], metrics["faces"], model=model, lock=lock
            )
            skin_review.prioritize(metrics)
        journal = json.loads(run.state.read_text())
        diagnostics = cr.prompts(
            report, metrics, journal.get("transition_plan"), journal.get("story")
        )
        proofs.append(dict(proof, measurements=metrics, diagnostics=diagnostics))
    packet = {
        "nonce": secrets.token_hex(16),
        "panel": viewers,
        "confidence_policy": "separate-intent-v1",
        "revision": rev,
        "scan": identity,
        "model": "qwen" if model == "qwen" else "local-mlx",
        "checkpoint": fingerprint,
        "coverage": "All adjacent frame pairs, sampled visual and face analysis, stereo measurements. Playback pending.",
        "proofs": proofs,
    }
    packet["id"] = packet_id(packet)
    with (run.dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        check(current(run) == rev and digest(scan) == identity, "Stale scan")
        run.verify_scan(rev)
        check(panel(run, rev, reports) == viewers, "Changed panel")
        for proof, report in zip(proofs, reports, strict=True):
            cr.focused_frames(
                report["file"],
                proof["diagnostics"],
                run.dir / "focus" / packet["id"] / proof["sha256"],
            )
        save(run.dir / ("packet-" + packet["id"] + ".json"), packet)
        save(run.dir / f"critic-{rev}.json", packet)
    return packet


def check_skin(proof, row):
    """The packet hash fixes the order of both candidates and their controls."""
    flags = proof["measurements"]["comparisons"]["lower_chroma"]
    if not flags or "controls" not in flags[0]:
        return  # No candidates, or a packet preceding lighting-aware review.
    entries = row.get("skin_review")
    check(
        isinstance(entries, list) and len(entries) == len(flags),
        "Review every lighting-matched candidate in packet order",
    )
    for flag, entry in zip(flags, entries, strict=True):
        check(isinstance(entry, dict), "Missing skin review")
        reason = entry.get("reason")
        check(
            isinstance(reason, str)
            and reason.strip().casefold().strip(". ")
            not in {"", "pending", "unchecked", "unknown", "unreviewed", "not checked"},
            "Explain each skin decision",
        )
        decision = entry.get("decision")
        check(
            decision in ("consistent", "intentional", "nonhuman", "invalid_sample"),
            "Unresolved color comparison",
        )
        if decision in ("consistent", "intentional"):
            index = entry.get("control")
            check(
                type(index) is int and 0 <= index < len(flag["controls"]),
                "Cite an inspected lighting control",
            )


def validate(packet, review):
    check(
        isinstance(review, dict) and review.get("packet") == packet["id"],
        "Stale packet",
    )
    check(
        review.get("independent") is True
        and isinstance(review.get("reviewer"), str)
        and review["reviewer"].strip(),
        "Independent reviewer required",
    )
    rows = review.get("proofs")
    check(
        isinstance(rows, list) and len(rows) == len(packet["proofs"]),
        "Review every proof",
    )
    passed = True
    for proof, row in zip(packet["proofs"], rows):
        n = proof["frames"]
        check(
            isinstance(row, dict)
            and row.get("sha256") == proof["sha256"]
            and row.get("coverage") == [0, n]
            and row.get("realtime") is True
            and row.get("monitored") is True,
            "Full synchronized playback required",
        )
        if "measurements" in proof:
            notes = row.get("technical_notes")
            check(
                isinstance(row.get("creative_notes"), str)
                and row["creative_notes"].strip()
                and isinstance(notes, dict)
                and all(
                    isinstance(notes.get(k), str) and notes[k].strip()
                    for k in ("motion", "panels", "faces", "skin", "sound")
                ),
                "Record creative impressions and separate technical checks",
            )
            if row.get("technical") == row.get("creative") == "pass":
                check_skin(proof, row)
                if "diagnostics" in proof:
                    check(
                        cr.concrete(row["creative_notes"])
                        and all(cr.concrete(text) for text in notes.values()),
                        "Concrete reviewer evidence required",
                    )
                    cr.answers(proof["diagnostics"], row.get("checks", {}))
                if "continuity" in proof["measurements"]:
                    check(
                        isinstance(notes.get("color"), str) and notes["color"].strip(),
                        "Record independent color continuity findings",
                    )
                check(
                    row.get("candidates_checked") is True
                    and row.get("manual_face_check") is True
                    and all(
                        note.strip().casefold().rstrip(".")
                        not in {
                            "pending",
                            "unreviewed",
                            "unchecked",
                            "unknown",
                            "not checked",
                        }
                        for note in (
                            row["creative_notes"],
                            *(
                                notes[k]
                                for k in ("motion", "panels", "faces", "skin", "sound")
                            ),
                        )
                    ),
                    "Resolve outstanding candidates and check faces manually before passing",
                )
        for key in ("technical", "creative"):
            check(row.get(key) in ("pass", "revise", "stop"), "Missing verdict")
            passed &= row[key] == "pass"
        findings = row.get("findings")
        check(isinstance(findings, list), "List findings")
        for item in [row.get("protect"), *findings]:
            check(
                isinstance(item, dict)
                and type(item.get("frame")) is int
                and 0 <= item["frame"] < n,
                "Cite a valid frame",
            )
            keys = (
                ("reason",)
                if item is row["protect"]
                else ("evidence", "confidence", "correction", "recheck")
            )
            check(
                all(isinstance(item.get(k), str) and item[k].strip() for k in keys),
                "Incomplete evidence",
            )
        if packet.get("confidence_policy") == "separate-intent-v1":
            for finding in findings:
                levels = ("high", "medium", "low")
                intent = finding.get("intent")
                certainty = finding.get("intent_confidence")
                check(
                    finding["confidence"] in levels
                    and intent in ("intentional", "unintentional", "unknown")
                    and (
                        certainty == "unknown"
                        if intent == "unknown"
                        else certainty in levels
                    ),
                    "Separate technical confidence from editorial intent and intent_confidence",
                )
        if "panel" in packet:
            for f in findings:
                check(
                    type(f.get("end")) is int
                    and f["frame"] < f["end"] <= n
                    and f.get("severity") in ("minor", "major", "blocking")
                    and isinstance(f.get("skill"), str)
                    and f["skill"].strip(),
                    "Record end, severity and affected skill",
                )
                check(
                    not f.get("resolved") or cr.concrete(f.get("result")),
                    "Document actual recheck",
                )
        check(
            all(f.get("resolved") is True for f in findings)
            or "pass" != row["technical"]
            or "pass" != row["creative"],
            "Unresolved objection",
        )
        check(
            findings or row["technical"] == row["creative"] == "pass",
            "Explain objection",
        )
    return passed


def packet_id(packet):
    content = {key: value for key, value in packet.items() if key != "id"}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def load_packet(run, rev):
    path = run.dir / f"critic-{rev}.json"
    check(path.is_file(), "Run critic first")
    packet = json.loads(path.read_text())
    check(packet.get("id") == packet_id(packet), "Changed critic evidence")
    check(
        packet["revision"] == rev
        and packet["scan"] == digest(run.dir / f"av-{rev}.json"),
        "Changed scan",
    )
    return packet


def verify_panel(run, packet):
    if "panel" in packet:
        rev = packet["revision"]
        reports = json.loads((run.dir / f"av-{rev}.json").read_text())
        check(panel(run, rev, reports) == packet["panel"], "Screening changed")


def verdict(run, review):
    with (run.dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rev = current(run)
        run.verify_scan(rev)
        packet = load_packet(run, rev)
        verify_panel(run, packet)
        passed = validate(packet, review)
        name = review["reviewer"]
        check(
            "panel" in packet and name in packet["panel"]["reviewers"],
            "Unknown reviewer. Start a new screening for old packets",
        )
        check(packet["panel"]["eligible"], "Partial viewing cannot sign off")
        state = ledger(run)
        votes = state["votes"].setdefault(packet["id"], {})
        check(name not in votes, "Already reviewed")
        story = json.loads(run.state.read_text()).get("story")
        proofs = {r["sha256"]: r for r in review["proofs"]}
        if passed and all(validate(packet, prior) for prior in votes.values()):
            checks = review.get("rechecks", {})
            check(set(checks) == set(state["open"]), "Address every open objection")
            for key, issue in state["open"].items():
                entry = checks[key]
                sha = entry.get("sha256")
                check(
                    sha in proofs
                    and type(entry.get("frame")) is int
                    and 0 <= entry["frame"] < proofs[sha]["coverage"][1]
                    and cr.concrete(entry.get("result"))
                    and cr.concrete(entry.get("preserved")),
                    "Cite current proof and recheck the protected moment",
                )
                target = relocate(issue, story)
                if target is not None:
                    check(entry["frame"] == target, "Check the relocated source frame")
                elif issue.get("location"):
                    check(
                        cr.concrete(entry.get("removal")),
                        "Explain removed or retrimmed shot",
                    )
                if issue["sha256"] in proofs:
                    check(sha == issue["sha256"], "Review the affected proof")
                if entry.get("decision") == "fixed":
                    check(sha != issue["sha256"], "Fix requires a changed proof")
                else:
                    check(
                        entry.get("decision") == "adjudicated"
                        and name.strip().casefold()
                        != issue["reviewer"].strip().casefold()
                        and cr.concrete(entry.get("reason")),
                        "Disagreement requires another reviewer and explanation",
                    )
        for row in review["proofs"]:
            for i, f in enumerate(row["findings"]):
                if f.get("resolved") is True:
                    continue
                key = cr.digest([packet["id"], name, row["sha256"], i])
                state["open"][key] = dict(
                    f,
                    reviewer=name,
                    revision=rev,
                    sha256=row["sha256"],
                    protect=row["protect"],
                    location=location(story, f["frame"]),
                )
        votes[name] = review
        preference = cr.consensus(
            [
                dict(reviewer=n, ranking=r["ranking"])
                for n, r in votes.items()
                if "ranking" in r
            ],
            list(proofs),
        )
        approved = set(votes) == set(packet["panel"]["reviewers"]) and all(
            validate(packet, r) for r in votes.values()
        )
        if approved:
            for key, issue in state["open"].items():
                state["closed"].append(dict(id=key, issue=issue, packet=packet["id"]))
            state["open"] = {}
        save(run.dir / "review-history.json", state)
        return dict(
            passed=approved,
            revision=rev,
            open=list(state["open"]),
            received=len(votes),
            preference=preference,
        )


def require_pass(run, rev):
    packet = load_packet(run, rev)
    verify_panel(run, packet)
    state = ledger(run)
    check(not state["open"], "Unresolved reviewer objections")
    if "panel" not in packet:
        path = run.dir / f"verdict-{packet['id']}.json"
        check(
            not (run.dir / f"screen-{rev}.json").exists()
            and path.is_file()
            and validate(packet, json.loads(path.read_text())),
            "Independent audiovisual signoff pending",
        )
        return path.name
    votes = state["votes"].get(packet["id"], {})
    check(
        packet["panel"]["eligible"]
        and set(votes) == set(packet["panel"]["reviewers"])
        and all(
            r["reviewer"] == name and validate(packet, r) for name, r in votes.items()
        ),
        "Independent audiovisual signoff pending",
    )
    return "review-history.json"
