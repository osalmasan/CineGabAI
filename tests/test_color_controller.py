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
    if stage in ("exposure", "post"):
        row["exposure_exception"] = "Native scopes only for this synthetic fixture"
    if stage == "rough":
        row.update(prime=["exposure"])
    if stage == "look":
        row.update(curve_goal="preserve",curve_reason="Matched tones already hold")
    if stage == "skin":
        row.update(saturation=dict(control="preserve"), window=dict(control="preserve"))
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
    if stage in ("rough", "balance", "exposure", "match", "post"):
        row.update(light="shade", neutral_light="shade", subject="cheek", levels=[6,50,90])
    if stage in ("match", "post"):
        row.update(regions=dict(subject=[[33,.3],[34,.3]], background=[[180,.1],[181,.1]],
                                background_id="pier"))
        row.update(comparison="split", motion_checked=True, samples=[[0,50],[2,50],[11,51]])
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

    def test_advice_on_resume_and_clean_look(self):
        self.advance("look")
        view = cp.status(self.r)["clips"][0]
        self.assertEqual(view["scope_review"]["delta"]["control"], "skin")
        clean = event(self.r.dir, "A", "look")
        view = send(self.r, "record", clean)["clips"][0]
        self.assertIsNone(view["curve_plan"])
        row = event(self.r.dir, "B", "look")
        row.update(curve_goal="color_by_tone", correction="adjusted")
        with self.assertRaisesRegex(ValueError, "trial"):
            send(self.r, "record", row)
        for key in ("curve_goal","curve_reason"):
            incomplete = event(self.r.dir,"B","look")
            del incomplete[key]
            with self.assertRaisesRegex(ValueError, "curve"):
                send(self.r, "record", incomplete)
        send(self.r, "record", event(self.r.dir,"B","look"))
        view = send(self.r, "record", event(self.r.dir, "A", "post"))["clips"][0]
        self.assertEqual(view["scope_review"]["delta"]["control"], "match")

    def test_rgb16_trial_and_changed_evidence(self):
        from fractions import Fraction
        import av
        import numpy as np

        self.advance("look")
        paths = []
        rgb = np.arange(3072, dtype=np.uint16).reshape(32, 32, 3) + 20000
        rgb[:, :16, 0] += 2500
        for name in ("matched", "trial"):
            if name == "trial":
                rgb[:, 16:] += 1500
            path = self.r.dir / (name + ".tif")
            paths.append(str(path))
            codec = av.CodecContext.create("tiff", "w")
            codec.width = codec.height = 32
            codec.pix_fmt = "rgb48le"
            codec.time_base = Fraction(1, 1)
            path.write_bytes(
                bytes(
                    codec.encode(av.VideoFrame.from_ndarray(rgb, format="rgb48le"))[0]
                )
            )
        spec = dict(
            goal="shape_tone",
            direction="increase",
            target="sky",
            protect=["subject"],
            frame=2,
            clip="A",
            anchor="A",
            rec709_g24=True,
            anchor_pct=33,
            regions=dict(subject=[0, 0, 16, 32], sky=[16, 0, 16, 32]),
            before=dict(tiff=paths[0]),
            after=dict(tiff=paths[1]),
        )
        row = dict(
            event(self.r.dir, "A", "look"), correction="adjusted", curve_goal="shape_tone", curve_trial=spec,
            curve_reason="Open the sky", curve_skin="subject", curve_motion=True
        )
        with self.assertRaisesRegex(ValueError, "skin"):
            send(self.r,"record",dict(row,curve_skin="sky"))
        with self.assertRaisesRegex(ValueError, "motion"):
            send(self.r,"record",dict(row,curve_motion=False))
        with self.assertRaisesRegex(ValueError, "separate"):
            cp.curve_trial(dict(spec, after=spec["before"]))
        with self.assertRaisesRegex(ValueError, "clip"):
            send(self.r, "record", dict(row, curve_trial=dict(spec, clip="B")))
        view = send(self.r, "record", row)["clips"][0]
        self.assertIn("scope_pair",view["curve_trial"])
        self.assertGreater(view["curve_trial"]["target_delta"], 2)
        self.assertEqual(view["curve_trial"]["status"], "inspect_motion")
        path.write_bytes(b"changed")
        view = cp.status(self.r)["clips"][0]
        self.assertIn("reset look", view["blocked_by"])
        self.assertIsNone(view["curve_trial"])

    def test_exposure_requires_evidence_or_explicit_exception(self):
        self.advance("exposure")
        row = event(self.r.dir, "A", "exposure")
        del row["exposure_exception"]
        with self.assertRaisesRegex(ValueError, "exposure_check"):
            send(self.r, "record", row)
        self.assertEqual(cp.status(self.r)["next"]["stage"], "exposure")

    def test_rgb16_journal_review_and_stale_source(self):
        from fractions import Fraction
        import av
        import numpy as np

        self.advance("exposure")
        path = self.r.dir / "anchor.tif"
        rgb = np.arange(3072, dtype=np.uint16).reshape(32, 32, 3) + 20000
        rgb[:, :16, 0] += 2500
        codec = av.CodecContext.create("tiff", "w")
        codec.width = codec.height = 32
        codec.pix_fmt = "rgb48le"
        codec.time_base = Fraction(1, 1)
        path.write_bytes(
            bytes(codec.encode(av.VideoFrame.from_ndarray(rgb, format="rgb48le"))[0])
        )
        row = event(self.r.dir, "A", "exposure")
        del row["exposure_exception"]
        spec = row["exposure_check"] = dict(
            tiff=str(path), rec709_g24=True, clip="A", frame=3, anchor="A"
        )
        with self.assertRaisesRegex(ValueError, "clip, frame"):
            send(self.r, "record", row)
        spec["frame"] = 2
        with self.assertRaisesRegex(ValueError, "exposure_review"):
            send(self.r, "record", row)
        row["exposure_review"] = "Verified shadow detail against the lighting reference"
        spec["reference"] = str(path)
        with self.assertRaisesRegex(ValueError, "separate exposure exports"):
            send(self.r, "record", row)
        retry = self.r.dir / "retry.tif"
        retry.write_bytes(path.read_bytes())
        spec["reference"] = str(retry)
        with self.assertRaisesRegex(ValueError, "Native mismatch"):
            send(self.r, "record", row)
        del spec["reference"]
        spec["control"] = str(retry)
        view = send(self.r, "record", row)
        self.assertEqual(view["clips"][0]["exposure_checks"]["exposure"], "review")
        path.write_bytes(b"changed")
        self.assertIn("reset exposure", cp.status(self.r)["clips"][0]["blocked_by"])

    def test_post_requires_fresh_exposure_evidence(self):
        self.advance("post")
        row = event(self.r.dir, "A", "post")
        del row["exposure_exception"]
        with self.assertRaisesRegex(ValueError, "exposure_check"):
            send(self.r, "record", row)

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


class LightingSequence(unittest.TestCase):
    def sample(self, frame, level, offset=0):
        return dict(
            clip="A",
            frame=frame,
            anchor="A",
            anchor_pct=40,
            offset_pct=offset,
            tiff=str(frame),
            level=level,
        )

    def measure(self, spec):
        return dict(
            decision="preserve",
            reasons=[],
            files={spec["tiff"]: "abc"},
            regions={
                "subject": dict(
                    median_pct=spec["level"],
                    residual_pct=spec["level"] - 40 - spec["offset_pct"],
                )
            },
        )

    def test_continuity_respects_motivated_offsets(self):
        a = self.sample(2, 40)
        a["samples"] = [self.sample(1, 30, -10), self.sample(5, 50, 10)]
        with patch.object(cp, "measure_frame", self.measure):
            r = cp.exposure_check(a)
            self.assertEqual(r["decision"], "preserve")
            self.assertEqual(len(r["files"]), 3)
            a["samples"][0]["offset_pct"] = 0
            self.assertIn("subject_continuity", cp.exposure_check(a)["reasons"])
            a["samples"][0]["clip"] = "B"
            with self.assertRaises(ValueError):
                cp.exposure_check(a)

    def test_native_mismatch_in_other_frame_blocks(self):
        a = self.sample(1, 40)
        b = self.sample(2, 40)
        a["samples"] = [b]
        hold = dict(self.measure(b), decision="hold", reasons=["native_mismatch"])
        with patch.object(cp, "measure_frame", side_effect=[self.measure(a), hold]):
            self.assertEqual(cp.exposure_check(a)["decision"], "hold")
