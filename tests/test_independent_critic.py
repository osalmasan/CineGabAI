import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

import creative_review as cr
import independent_critic as critic
from travel_agent import Run


def fixture(path, rate=30, count=60):
    with av.open(str(path), "w") as out:
        v = out.add_stream("mpeg4", rate=rate)
        v.cctx.width, v.cctx.height = 192, 108
        a = out.add_stream("pcm_s16le", rate=48000)
        a.cctx.layout = "stereo"
        for i in range(count):
            rgb = np.full((108, 192, 3), 200 if i >= 30 else 20, np.uint8)
            out.mux(v.encode(av.VideoFrame.from_ndarray(rgb, "rgb24")))
        out.mux(v.encode())
        samples = np.zeros((2, 96000), np.float32)
        samples[:, 48000:49000] = 0.7
        frame = av.AudioFrame.from_ndarray(samples, format="fltp", layout="stereo")
        frame.sample_rate = 48000
        out.mux(a.encode(frame))
        out.mux(a.encode())


class CriticTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.r = Run(root, "private")
        self.r.start("secret rationale", "edit")
        state = json.loads(self.r.state.read_text())
        state["phase"] = "review"
        self.r.state.write_text(json.dumps(state))
        self.path = root / "secret.mov"
        fixture(self.path)
        self.r.scan([self.path])
        self.seed_reading()
        self.start_mocks()

    def seed_reading(self):
        batch = critic.screen(self.r, ["reader"])
        notes = {
            k: dict(frame=30, note=k + " is shaped by the flash in the transition.")
            for k in cr.FIELDS
        }
        critic.reading(self.r, cr.response(batch, "reader", [notes], ["synchronized"]))

    def start_mocks(self):
        mock = patch(
            "qwen_review.infer",
            side_effect=lambda images, *a, **kw: (
                ['["interior","no","unknown"]'] * len(images),
                {},
            ),
        )
        detector = patch(
            "critic_evidence.rectangles",
            side_effect=lambda frames: [None] * len(frames),
        )
        detector.start()
        self.addCleanup(detector.stop)
        self.infer = mock.start()
        self.addCleanup(mock.stop)

    def test_source_reference(self):
        reference = self.path.with_name("hidden.mov")
        fixture(reference)
        packet = critic.prepare(self.r, color_sources=[reference])
        self.assertNotIn("hidden", json.dumps(packet))
        result = packet["proofs"][0]["measurements"]["source_color"]
        self.assertEqual(result["frames"], 60)
        self.assertEqual(result["cheeks"], [])
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["excluded"], 60)
        self.assertEqual(result["sha256"], critic.digest(reference))
        with self.assertRaisesRegex(ValueError, "one color source"):
            critic.prepare(self.r, color_sources=[reference, reference])

    def test_reject_mistimed_color_sources(self):
        reference = self.path.with_name("unaligned.mov")
        for rate, count, error in [
            (25, 60, "frame rate"),
            (30, 59, "length"),
            (30, 61, "length"),
        ]:
            with self.subTest(rate=rate, count=count):
                fixture(reference, rate, count)
                with self.assertRaisesRegex(ValueError, error):
                    critic.prepare(self.r, color_sources=[reference])

    def test_aligned_blind(self):
        packet = critic.prepare(self.r)
        self.assertNotIn("secret", json.dumps(packet))
        self.assertNotIn("private", json.dumps(packet))
        proof = packet["proofs"][0]
        row = next(w for w in proof["windows"] if w["start"] == 30)
        metrics = proof["measurements"]
        self.assertEqual(metrics["temporal"]["pairs"], 59)
        self.assertEqual(metrics["frame_color"]["frames"], 60)
        self.assertTrue(metrics["unavailable"])
        self.assertEqual(row["samples"][0], 30)
        self.assertEqual(row["seconds"], 1)
        self.assertLessEqual(abs(row["nearest_hit_offset_frames"]), 2)
        self.assertTrue(proof["quiet"])
        self.assertEqual(row["scene"], "interior")
        self.assertEqual(packet["model"], "qwen")
        with self.assertRaises(ValueError):
            critic.require_pass(self.r, 0)

    def test_color_review_gate(self):
        scan = self.r.dir / "av-0.json"
        reports = json.loads(scan.read_text())
        reports[0]["cuts"] = [20, 40]
        scan.write_text(json.dumps(reports))
        import critic_evidence as ce

        original = ce.face

        def synthetic(rgb, box, index):
            scene = np.full_like(rgb, 120)
            scene[27:81, 48:144] = [155, 138, 132] if index < 20 else [180, 133, 108]
            return original(scene, box, index)

        self.infer.side_effect = lambda images, *a, **kw: (["person"] * len(images), {})
        with (
            patch(
                "critic_evidence.rectangles",
                side_effect=lambda frames: (
                    [{"face": [[0.25, 0.25, 0.75, 0.75]]}] * len(frames)
                ),
            ),
            patch("critic_evidence.face", side_effect=synthetic),
        ):
            packet = critic.prepare(self.r)
        review = self.passing_review(packet)
        row = review["proofs"][0]
        row["technical_notes"].update(
            faces="Synthetic crops checked", skin="Inspected two matching controls"
        )
        flags = packet["proofs"][0]["measurements"]["comparisons"]["lower_chroma"]
        self.assertTrue(flags)
        self.assertEqual(len(flags[0]["controls"]), 2)
        with self.assertRaisesRegex(ValueError, "lighting-matched"):
            critic.verdict(self.r, review)
        row["skin_review"] = [
            {
                "decision": "intentional",
                "control": 0,
                "reason": "Synthetic contrast is intentional.",
            }
            for f in flags
        ]
        self.assertTrue(critic.verdict(self.r, review)["passed"])

    def test_verdict(self):
        packet = critic.prepare(self.r)
        review = self.passing_review(packet)
        row = review["proofs"][0]
        for key, value in (
            ("candidates_checked", "pending"),
            ("manual_face_check", False),
            ("technical_notes", dict(row["technical_notes"], motion="Pending")),
            ("creative_notes", " "),
            ("technical_notes", {"sound": "ok"}),
            ("technical_notes", dict(row["technical_notes"], faces="")),
            ("monitored", False),
            ("coverage", [0, 59]),
            ("realtime", False),
            ("sha256", "stale"),
            ("findings", [{"frame": 70}]),
        ):
            with self.assertRaises(ValueError):
                critic.verdict(self.r, dict(review, proofs=[dict(row, **{key: value})]))
        with self.assertRaises(ValueError):
            critic.verdict(self.r, dict(review, independent=False))
        legacy = dict(
            packet,
            proofs=[
                {k: v for k, v in packet["proofs"][0].items() if k != "measurements"}
            ],
        )
        self.assertTrue(
            critic.validate(
                legacy,
                dict(
                    review,
                    proofs=[
                        {
                            k: v
                            for k, v in row.items()
                            if k
                            not in (
                                "technical_notes",
                                "creative_notes",
                                "candidates_checked",
                                "manual_face_check",
                            )
                        }
                    ],
                ),
            )
        )
        critic.verdict(self.r, review)
        critic.require_pass(self.r, 0)
        critic.prepare(self.r)
        with self.assertRaises(ValueError):
            critic.verdict(self.r, review)
        with self.assertRaises(ValueError):
            critic.require_pass(self.r, 0)
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            critic.prepare(self.r)

    def test_model_and_failure(self):
        with self.assertRaises(ValueError):
            critic.prepare(self.r, "unknown")
        self.infer.return_value = ([], {})
        self.infer.side_effect = None
        with self.assertRaises(ValueError):
            critic.prepare(self.r)

    @patch("travel_agent.color_pipeline.require_ready")
    def test_journal_gate(self, ready):
        with self.assertRaises(ValueError):
            self.r.step("review", "scan alone", "pass")
        packet = critic.prepare(self.r)
        row = {
            "sha256": packet["proofs"][0]["sha256"],
            "coverage": [0, 60],
            "realtime": True,
            "monitored": True,
            "technical": "pass",
            "candidates_checked": True,
            "manual_face_check": True,
            "creative_notes": "The contrast punctuates the hold.",
            "technical_notes": {
                "motion": "Verified the clean transition at 30.",
                "panels": "No competing panels.",
                "faces": "Checked manually, no faces in the test frames.",
                "skin": "No skin visible in source.",
                "sound": "Pulse aligns at 30.",
            },
            "creative": "pass",
            "protect": {"frame": 30, "reason": "contrast"},
            "findings": [],
            "checks": {
                q["id"]: q["topic"] + " checked around the change."
                for q in packet["proofs"][0]["diagnostics"]["questions"]
            },
        }
        critic.verdict(
            self.r,
            {
                "packet": packet["id"],
                "reviewer": "reader",
                "independent": True,
                "proofs": [row],
            },
        )
        self.r.step("review", "checked", "pass")
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.r.step("deliver", "wrong proof")

    def test_config(self):
        folder = self.r.dir / "model"
        folder.mkdir()
        (folder / "config.json").write_text("{}")
        weights = folder / "model.safetensors"
        weights.write_bytes(b"local")
        pin = critic.model_identity(str(folder))
        packet = critic.prepare(self.r, str(folder), pin)
        self.assertEqual(self.infer.call_args.kwargs["folder"], folder)
        self.assertEqual(packet["checkpoint"], pin)
        weights.write_bytes(b"new")
        with self.assertRaises(ValueError):
            critic.prepare(self.r, str(folder), pin)

    def test_objection_and_tampering(self):
        packet = critic.prepare(self.r)
        finding = {
            "frame": 30,
            "evidence": "abrupt flash",
            "end": 31,
            "severity": "major",
            "skill": "rhythm-editor",
            "confidence": "medium",
            "correction": "compare clean cut",
            "recheck": "inspect frames 29-31",
        }
        row = {
            "sha256": packet["proofs"][0]["sha256"],
            "coverage": [0, 60],
            "realtime": True,
            "monitored": True,
            "technical": "pass",
            "candidates_checked": True,
            "manual_face_check": True,
            "creative_notes": "The contrast punctuates the hold.",
            "technical_notes": {
                "motion": "Verified the clean transition at 30.",
                "panels": "No competing panels.",
                "faces": "Checked manually, no faces in the test frames.",
                "skin": "No skin visible in source.",
                "sound": "Pulse aligns at 30.",
            },
            "creative": "pass",
            "protect": {"frame": 30, "reason": "contrast"},
            "findings": [finding],
        }
        review = {
            "packet": packet["id"],
            "reviewer": "reader",
            "independent": True,
            "proofs": [row],
        }
        with self.assertRaises(ValueError):
            critic.verdict(self.r, review)
        row["creative"] = "revise"
        with self.assertRaisesRegex(ValueError, "intent"):
            critic.validate(packet, review)
        legacy = dict(packet)
        legacy.pop("confidence_policy", None)
        self.assertFalse(critic.validate(legacy, review))
        finding.update(intent="unknown", intent_confidence="unknown")
        self.assertFalse(critic.verdict(self.r, review)["passed"])
        with self.assertRaises(ValueError):
            critic.require_pass(self.r, 0)
        packet["proofs"] = []
        (self.r.dir / "critic-0.json").write_text(json.dumps(packet))
        with self.assertRaisesRegex(ValueError, "Changed critic evidence"):
            critic.load_packet(self.r, 0)

    def passing_review(self, packet):
        return {
            "packet": packet["id"],
            "reviewer": "reader",
            "independent": True,
            "proofs": [
                {
                    "sha256": packet["proofs"][0]["sha256"],
                    "coverage": [0, 60],
                    "realtime": True,
                    "monitored": True,
                    "technical": "pass",
                    "candidates_checked": True,
                    "manual_face_check": True,
                    "creative_notes": "The contrast punctuates the hold.",
                    "technical_notes": {
                        "motion": "Verified the clean transition at 30.",
                        "panels": "No competing panels.",
                        "faces": "Checked manually, no faces in the test frames.",
                        "skin": "No skin visible in source.",
                        "sound": "Pulse aligns at 30.",
                    },
                    "creative": "pass",
                    "protect": {"frame": 30, "reason": "contrast"},
                    "findings": [],
                    "checks": {
                        q["id"]: q["topic"] + " checked around the change."
                        for q in packet["proofs"][0]["diagnostics"]["questions"]
                    },
                }
            ],
        }


class RoutingTest(unittest.TestCase):
    def test_critic_assignment(self):
        from orchestrator import packet

        job = {
            "text": "Review independent audiovisual critic packet",
            "role": "creative",
            "resources": [],
        }
        self.assertEqual(packet(job)["skill"], "cinematic-critic")

    def test_blind_study_routing(self):
        from orchestrator import packet
        from task_intake import classify

        text = "Review independent audiovisual critic packet for blind study"
        role, _, resources = classify(text)
        self.assertEqual(
            packet({"text": text, "role": role, "resources": list(resources)})["skill"],
            "cinematic-critic",
        )
