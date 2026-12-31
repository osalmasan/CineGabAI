import json, sys, tempfile, unittest, hashlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from travel_agent import Run
import color_pipeline as cp


def inventory(ids="AB"):
    return dict(
        operator="editor",
        timeline="locked v1",
        clips=[
            dict(id=i, frames=12, group="day", anchor=ids[0], camera="cam1", skin=True)
            for i in ids
        ],
    )


def report(folder, stage, ids="AB"):
    path = folder / (stage + ".json")
    (folder / "final.mov").write_bytes(b"fixture")
    reading = dict(low=0.05, mid=0.50, high=0.93, black=0.01, clipped=0)
    shots = [
        dict(
            id=i,
            scene="day",
            exposure=dict(anchor=ids[0]),
            anchor=ids[0],
            frames=[dict(before=reading, after=reading)] * 12,
            parade=[dict(frame=k * 12 + 2, after=[0.64, 0.65, 0.63])],
            skin=[dict(frame=k * 12 + 2, after=dict(angle=33, chroma=0.3))],
        )
        for k, i in enumerate(ids)
    ]
    path.write_text(
        json.dumps(
            dict(
                stage=stage,
                issues=[],
                shots=shots,
                render_sha256=hashlib.sha256(b"fixture").hexdigest(),
                review=[
                    dict(id=i, start=k * 12, end=k * 12 + 11, issues=[])
                    for k, i in enumerate(ids)
                ],
            )
        )
    )
    return str(path)


def event(folder, i, stage, ids="AB"):
    row = dict(
        clip=i,
        stage=stage,
        note="Checked detail on the pier",
        actor="editor",
        verdict="pass",
    )
    if stage in ("cst", "rough", "balance", "exposure", "skin", "look"):
        row["correction"] = "preserved"
    if stage == "technical":
        row.update(
            balance_verified=True,
            exposure_verified=True,
            subject_verified=True,
            match_verified=True,
        )
    if stage == "camera":
        row.update(profile="Rec709", transform="display pass-through")
    if stage in cp.MEASURED:
        row.update(
            source="render",
            frame=2,
            waveform=[5, 50, 93],
            black=0.01,
            clipped=0.0,
            neutral="white hull in shade",
            rgb=[64, 65, 63],
            skin=[33, 0.3],
        )
    if stage == "match":
        row.update(anchor=ids[0])
    if stage in ("match", "post"):
        row["report"] = report(folder, "look" if stage == "post" else "match", ids)
    if stage == "qc":
        row.update(actor="critic", motion=True, detail=True, continuity=True)
    return row


def send(run, action, data):
    return cp.update(run, action, data, cp.status(run)["version"])


def complete(run, ids="AB"):
    send(run, "init", inventory(ids))
    for stage in cp.STAGES:
        for i in ids:
            send(run, "record", event(run.dir, i, stage, ids))
    return send(
        run,
        "sequence",
        dict(
            proof=str(run.dir / "final.mov"),
            order=list(ids),
            frames=12 * len(ids),
            cuts=[12 * k for k in range(1, len(ids))],
            playback=True,
            returns=True,
            reload=True,
            verdict="pass",
            actor="critic",
            note="Full review passed",
        ),
    )


class Color(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Run(tmp.name, "film")
        self.r.start("Grade only", "edit")
        for p in ("brief", "discover", "shape", "spot", "edit"):
            self.r.step(p, "test")

    def advance(self, until):
        send(self.r, "init", inventory())
        for s in cp.STAGES:
            if s == until:
                return
            for i in "AB":
                send(self.r, "record", event(self.r.dir, i, s))

    def test_placeholder(self):
        with self.assertRaises(ValueError):
            self.r.step("finish", "done")

    def test_resume_and_concurrency(self):
        self.advance("balance")
        self.assertEqual(self.r.next()["color"]["next"]["stage"], "balance")
        v = cp.status(self.r)["version"]
        with self.assertRaises(ValueError):
            cp.update(self.r, "record", event(self.r.dir, "A", "look"), v)
        with (
            patch.object(cp.os, "replace", side_effect=OSError("interruption")),
            self.assertRaises(OSError),
        ):
            send(self.r, "record", event(self.r.dir, "A", "balance"))
        again = Run(self.r.home, "film")
        self.assertEqual(cp.status(again)["version"], v)
        send(again, "record", event(self.r.dir, "A", "balance"))
        with self.assertRaises(ValueError):
            cp.update(self.r, "record", event(self.r.dir, "A", "balance"), v)

    def test_bad_scopes(self):
        self.advance("baseline")
        for bad in [
            dict(waveform=[4, 99, 3]),
            dict(black=float("nan")),
            dict(rgb=None),
            dict(skin=[]),
            dict(source="guess"),
            dict(frame=12),
            dict(neutral=""),
            dict(clipped=True),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                send(self.r, "record", dict(event(self.r.dir, "A", "baseline"), **bad))

    def test_hold(self):
        self.advance("exposure")
        send(self.r, "record", dict(event(self.r.dir, "A", "exposure"), verdict="hold"))
        self.assertEqual(cp.status(self.r)["blocked"], 1)
        with self.assertRaises(ValueError):
            send(self.r, "record", event(self.r.dir, "A", "skin"))

    def test_stale_reports_and_revision(self):
        self.assertTrue(complete(self.r)["ready"])
        self.r.step("finish", "done")
        (self.r.dir / "look.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.r.step("review", "ok", "pass")
        self.r.step("review", "repair", "revise")
        self.r.step("edit", "fixed")
        self.assertFalse(cp.status(self.r)["ready"])

    def test_anchor_reset(self):
        complete(self.r)
        state = send(
            self.r, "reset", dict(clip="A", stage="balance", note="changed WB")
        )
        self.assertFalse(state["ready"])
        self.assertEqual([i["stage"] for i in state["clips"]], ["balance", "match"])
        with self.assertRaises(ValueError):
            self.r.step("finish", "done")

    def test_qc_and_playback(self):
        self.advance("qc")
        with self.assertRaises(ValueError):
            send(self.r, "record", dict(event(self.r.dir, "A", "qc"), actor="editor"))
        with self.assertRaises(ValueError):
            send(self.r, "sequence", dict(order=["B", "A"]))
        with self.assertRaises(ValueError):
            self.r.step("finish", "done")

    def test_technical_lock_and_tonal_review(self):
        self.advance("technical")
        send(self.r, "record", event(self.r.dir, "A", "technical"))
        with self.assertRaises(ValueError):
            send(self.r, "record", event(self.r.dir, "A", "look"))
        send(
            self.r,
            "reset",
            dict(clip="A", stage="balance", shared=False, note="Revisit shadow detail"),
        )
        with self.assertRaises(ValueError):
            send(
                self.r,
                "record",
                dict(event(self.r.dir, "A", "balance"), waveform=[18, 55, 98]),
            )

    def test_replaced_proof_blocks_finish(self):
        complete(self.r)
        (self.r.dir / "match.json").write_text("changed")
        self.assertFalse(cp.status(self.r)["ready"])
        with self.assertRaises(ValueError):
            self.r.step("finish", "proof")

    def test_shared_reset_and_recovery(self):
        complete(self.r)
        state = send(
            self.r,
            "reset",
            dict(clip="B", stage="cst", shared=True, note="Correct shared transform"),
        )
        self.assertEqual([c["stage"] for c in state["clips"]], ["cst", "cst"])
        self.assertFalse(state["ready"])

    def test_sequence_rejects_missing_cut(self):
        self.advance("not-a-stage")
        with self.assertRaises(ValueError):
            send(
                self.r,
                "sequence",
                dict(
                    order=["A", "B"],
                    frames=24,
                    cuts=[],
                    playback=True,
                    returns=True,
                    reload=True,
                    verdict="pass",
                    actor="critic",
                    note="Full review",
                ),
            )

    def test_group_required(self):
        plan = inventory()
        plan["clips"][1]["group"] = "night"
        with self.assertRaises(ValueError):
            send(self.r, "init", plan)

    def test_rejects_empty_report(self):
        self.advance("match")
        row = event(self.r.dir, "A", "match")
        path = Path(row["report"])
        data = json.loads(path.read_text())
        data.pop("shots", None)
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            send(self.r, "record", row)

    def test_validated_reviewer_and_handoff(self):
        complete(self.r)
        self.r.step("finish", "playback complete")
        self.assertNotIn("color", self.r.next())
        self.r.step("review", "bad cut", "revise")
        self.r.step("edit", "new cut")
        with self.assertRaises(ValueError):
            cp.update(self.r, "init", inventory(), 0, "0")

    def test_unknown_neutral_and_skin_exception(self):
        self.advance("balance")
        row = event(self.r.dir, "A", "balance")
        del row["rgb"]
        row.update(wb="hold", neutral_exception="No credible neutral in amber light")
        send(self.r, "record", row)
        self.assertEqual(cp.status(self.r)["clips"][0]["stage"], "exposure")

    def test_grade_only(self):
        r = Run(self.r.home, "standalone")
        self.assertTrue(complete(r)["ready"])
        self.assertFalse(r.state.exists())

    def test_tampering_and_identity(self):
        self.advance("match")
        row = event(self.r.dir, "A", "match")
        with self.assertRaises(ValueError):
            send(self.r, "record", dict(row, rgb=[60, 60, 60]))
        with self.assertRaises(ValueError):
            send(self.r, "record", dict(row, anchor="B"))
        with self.assertRaises(ValueError):
            send(self.r, "record", dict(row, actor="critic"))

    def test_changed_playback_invalidates_gate(self):
        complete(self.r)
        (self.r.dir / "final.mov").write_bytes(b"changed")
        self.assertFalse(cp.status(self.r)["ready"])
        with self.assertRaises(ValueError):
            self.r.step("finish", "video changed")

    def test_no_correction_by_assumption(self):
        self.advance("balance")
        row = event(self.r.dir, "A", "balance")
        row.pop("correction", None)
        with self.assertRaises(ValueError):
            send(self.r, "record", row)

    def test_guard_technical_gate(self):
        self.advance("technical")
        row = event(self.r.dir, "A", "technical")
        row["exposure_verified"] = False
        with self.assertRaises(ValueError):
            send(self.r, "record", row)
