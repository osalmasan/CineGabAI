import json
import unittest
from unittest.mock import patch

import numpy as np
import test_story_cut

import sound_design as sd
import sound_layer as sl
from story_cut import picture, plan
from travel_agent import Run


class Design(unittest.TestCase):
    def setUp(self):
        test_story_cut.StoryCut.setUp(self)
        self.r = plan(self.rows, self.spec)
        self.file = self.home / "noise.wav"
        x = np.random.default_rng(1).normal(0, 0.02, (48000, 2))
        x[8000] = 0.3
        sl.write(self.file, x)
        self.p = sd.draft(self.r)
        self.fx = {
            "role": "Foley",
            "action": "add",
            "reason": "contact",
            "frame": 50,
            "source": sd.asset(self.file, "generated", "fixture"),
            "start": 0,
            "length": 16000,
            "anchor": 8000,
            "db": -3,
            "pan": 0,
            "fade": 240,
        }
        self.p["events"] = [self.fx]

    def test_local_peak(self):
        x = np.zeros((96000, 2))
        bed = np.zeros_like(x)
        x[[100, 90000]] = 0.1
        bed[100] = 0.949
        y = sl.protect(bed, [x], [], 30)[0]
        self.assertLessEqual(abs(bed + y).max(), 0.951)
        self.assertAlmostEqual(y[90000, 0], 0.1)

    def test_lock(self):
        shifted = json.loads(json.dumps(self.r))
        shifted["shots"][1]["record"] += 1
        self.assertNotEqual(sd.lock(self.r), sd.lock(shifted))
        with self.assertRaises(ValueError):
            sd.render(shifted, self.p)
        self.file.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            sd.render(self.r, self.p)

    def test_overlap_and_placement(self):
        self.p["events"].append(dict(self.fx, frame=54))
        stems, ledger = sd.render(self.r, self.p)
        self.assertEqual(ledger[0]["start"] + 8000, 80000)
        self.assertEqual(len(ledger), 2)
        self.assertTrue(np.any(stems["Foley"][80000]))
        self.assertFalse(np.array_equal(stems["Foley"][:, 0], stems["Foley"][:, 1]))

    def test_silence_and_choices(self):
        self.p["protect"] = [[40, 60]]
        stems, log = sd.render(self.r, self.p)
        self.assertEqual(log[0]["status"], "suppressed")
        self.assertFalse(stems["Foley"].any())
        self.assertEqual(sd.decide(100, [], [[97, 102]], [], False), "silence")
        self.assertEqual(sd.decide(100, [101], [], [], False), "keep")
        self.assertEqual(sd.decide(100, [], [], [[90, 110]], False), "duck")
        self.assertEqual(sd.decide(100, [], [], [], True), "keep")
        self.assertEqual(sd.decide(100, [], [], [], False), "add")

    def test_voice(self):
        self.p["voices"] = [[48, 52]]
        a, _ = sd.render(self.r, self.p)
        self.p["voices"] = []
        b, _ = sd.render(self.r, self.p)
        self.assertAlmostEqual(
            float(a["Foley"][80000, 0] / b["Foley"][80000, 0]),
            10 ** (-6 / 20),
            places=4,
        )

    def test_qc(self):
        directory = self.home / "out"
        sd.build(self.r, self.p, directory)
        m = directory / "sound.json"
        expected = sd.validate(self.r, m)
        x = sd.read(directory / "Mix.wav")
        self.assertTrue(sd.compare(expected, x)["passed"])
        for bad in [x * 0.01, np.roll(x, 1600, axis=0), x * 0]:
            self.assertFalse(sd.compare(expected, bad)["passed"])
        (directory / "Foley.wav").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            sd.validate(self.r, m)

    def test_handles_and_rights(self):
        with self.assertRaises(ValueError):
            sd.asset(self.file, "unknown", "test")
        with self.assertRaises(ValueError):
            sd.asset(self.file, "CC-BY", "test")
        self.fx["frame"] = 0
        with self.assertRaises(ValueError):
            sd.render(self.r, self.p)

    def test_journal(self):
        run = Run(self.home, "scene")
        run.start(
            "scene", "edit", edition="portable", editorial=True, sound_design=True
        )
        for phase in ("brief", "discover"):
            run.step(phase, "ok")
        run.step("shape", "ok", story=self.r)
        run.step("spot", "ok")
        run.step("edit", "ok", picture_rows=picture(self.r))
        with patch("color_pipeline.require_ready"):
            with self.assertRaises(ValueError):
                run.step("finish", "ok")
            sd.build(self.r, self.p, self.home / "out")
            run.step("finish", "ok", sound=self.home / "out/sound.json")
            run.step("review", "again", "revise")
        self.assertNotIn("sound_manifest", json.loads(run.state.read_text()))

    def test_camera_clock(self):
        from test_playback import movie

        p = self.home / "offset.mov"
        movie(p, offset=800)
        with self.assertRaises(ValueError):
            sd.camera(p, 0, 9000)
        x = sd.camera(p, 800, 12000)
        self.assertEqual(np.argmax(x[:, 0] > 0.4), 6000)
        self.assertEqual(x.shape, (12000, 2))

    def test_profile(self):
        x = np.zeros((48000, 2))
        x[:, 0] = np.sin(np.arange(48000) * 2 * np.pi * 42 / 48000) * 0.8
        x[:, 1] = -x[:, 0]
        q = sd.profile(x)
        self.assertTrue(q["low_band_risk"])
        self.assertTrue(q["mono_risk"])
        self.assertFalse(sd.profile(x * 0)["audible"])

    def test_stale_revision(self):
        self.p["revision"] += 1
        with self.assertRaises(ValueError):
            sd.render(self.r, self.p)

    def test_anchors_and_suppression(self):
        self.p["protect"] = [[40, 60]]
        self.p["events"].append(dict(self.fx, frame=150))
        d = self.home / "other"
        sd.build(self.r, self.p, d)
        with self.assertRaises(ValueError):
            sd.validate(self.r, d / "sound.json")

    def test_stale_legacy_plan(self):
        with self.assertRaisesRegex(ValueError, "spot"):
            sl.build(
                self.file,
                {
                    "video_sha": "wrong",
                    "fps": 30,
                    "frames": 30,
                    "cues": [],
                    "protect": [],
                },
                self.home / "stale",
                lambda *_: None,
            )

    def test_missing_under_bed(self):
        x = np.random.default_rng(0).normal(0, 0.1, (48000, 2))
        y = x.copy()
        y[10000:12000] += 0.007
        self.assertTrue(sd.compare(x, x * 0.95)["passed"])
        self.assertFalse(sd.compare(x, y)["passed"])

    def test_music_priority(self):
        self.p["events"].append(
            {"action": "silence", "reason": "pause", "frame": 48, "until": 52}
        )
        stems, _log = sd.render(self.r, self.p)
        self.assertFalse(stems["Foley"][76800:83200].any())

    def test_spot(self):
        x = np.zeros((48000, 2))
        x[16000] = 1
        self.assertEqual(sd.spot(self.p, [10], x)[0]["action"], "keep")
        self.assertEqual(
            sd.spot(self.p, [10], x * 0, actions={10: "surface contact"})[0]["action"],
            "add",
        )

    def test_interchange(self):
        import xml.etree.ElementTree as ET
        from pathlib import Path

        parent = ET.Element("fcpxml")
        res = ET.SubElement(parent, "resources")
        project = ET.SubElement(parent, "project", name="fixture")
        seq = ET.SubElement(project, "sequence", duration="12s")
        spine = ET.SubElement(seq, "spine")
        for s in self.r["shots"]:
            a = ET.SubElement(res, "asset", id=s["id"], start="0s")
            ET.SubElement(a, "media-rep", src=Path(s["path"]).as_uri())
            ET.SubElement(
                spine,
                "asset-clip",
                ref=s["id"],
                srcEnable="video",
                offset=str(s["record"]) + "/30s",
                start=str(s["in"]) + "/30s",
                duration=str(s["out"] - s["in"]) + "/30s",
            )
        src = self.home / "src.fcpxml"
        dest = self.home / "new.fcpxml"
        ET.ElementTree(parent).write(src)
        sd.build(self.r, self.p, self.home / "layers")
        sd.interchange(self.r, self.home / "layers/sound.json", src, dest)
        clips = ET.parse(dest).findall(".//asset-clip/asset-clip")
        self.assertEqual([c.get("lane") for c in clips], ["-4"])
        self.assertEqual(clips[0].get("name"), "Foley")
        spine[0].set("start", "999s")
        ET.ElementTree(parent).write(src)
        with self.assertRaises(ValueError):
            sd.interchange(
                self.r, self.home / "layers/sound.json", src, self.home / "other.fcpxml"
            )

    def test_critic(self):
        cues = [
            {"action": "duck", "frame": t, "until": t + 10, "reason": "space"}
            for t in (5, 45, 69)
        ]
        cues.extend(
            {"role": "Foley", "action": "add", "status": "rendered", "frame": t}
            for t in (8, 70)
        )
        q = sd.critique(cues, 30)
        self.assertEqual(q["dense_ducks"], [69])
        self.assertEqual(q["close_details"], [70])
        self.assertEqual(sd.critique([], 30)["dense_ducks"], [])

    def test_delivered_gain(self):
        from test_playback import movie

        directory = self.home / "out"
        sd.build(self.r, self.p, directory)
        m = directory / "sound.json"
        path = self.home / "other.mov"
        movie(path)
        with self.assertRaises(ValueError):
            sd.delivery(self.r, m, path)

    def test_duplicate_routing(self):
        self.p["events"].append(dict(self.fx))
        with self.assertRaises(ValueError):
            sd.render(self.r, self.p)

    def test_action_evidence(self):
        bed = np.zeros((48000, 2))
        notes = sd.spot(self.p, [5, 10], bed, actions={10: "verified wheel contact"})
        self.assertEqual([m["action"] for m in notes], ["audition", "add"])
        self.assertEqual(sd.spot(self.p, [10], bed)[0]["action"], "audition")
        with self.assertRaises(ValueError):
            sd.spot(self.p, [5], bed[:, 0])

    def test_survey(self):
        q = sd.survey(self.r)
        self.assertEqual(len(q["production"]), len(self.r["shots"]))
        self.assertTrue(all(s["status"] == "unavailable" for s in q["production"]))
        self.assertFalse(q["events"])
