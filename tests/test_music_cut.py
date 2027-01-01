import json
import unittest
import wave
from fractions import Fraction
from unittest.mock import patch

import test_story_cut

import music_cut as mc
from story_cut import picture, plan
from travel_agent import Run


class Music(unittest.TestCase):
    def setUp(self):
        test_story_cut.StoryCut.setUp(self)
        self.path = self.home / "track.wav"
        with wave.open(str(self.path), "wb") as w:
            w.setparams((2, 2, 48000, 0, "NONE", ""))
            w.writeframes(bytes(4 * 48000 * 16))
        self.base = plan(self.rows, self.spec)
        self.cut = self.base["shots"][1]["record"]
        self.sheet = {
            "version": 1,
            "mode": "music-led",
            "revision": 0,
            "fps": "30",
            "source": mc.source(self.path),
            "rights": "own test",
            "origin": 0,
            "cues": [
                {
                    "sample": (self.cut + 7) * 1600,
                    "role": "downbeat",
                    "confirmed": True,
                    "confidence": 1,
                    "shot": self.base["shots"][1]["id"],
                    "event": "cut",
                    "offset": -2,
                    "tolerance": 1,
                }
            ],
        }

    def edit(self, **kw):
        return plan(self.rows, dict(self.spec, music=dict(self.sheet, **kw)))

    def test_modes(self):
        for mode in ("locked", "original"):
            self.assertEqual(picture(self.edit(mode=mode)), picture(self.base))
        self.assertEqual(self.edit(strategy="beat")["joins"][0]["frame"], self.cut + 7)
        r = self.edit()
        self.assertEqual(r["joins"][0]["frame"], self.cut + 5)
        self.assertEqual(r["music"]["events"][0]["error"], 0)
        self.assertEqual(
            r["shots"][-1]["record"] + r["shots"][-1]["out"] - r["shots"][-1]["in"], 360
        )
        self.assertEqual(self.edit(mode="locked", slips=[5])["music"]["origin"], 8000)
        self.assertEqual(picture(self.edit(strategy="hold")), picture(self.base))

    def test_event(self):
        s = self.base["shots"][1]
        t = s["record"] + 55 - s["in"]
        cue = dict(self.sheet["cues"][0], event=55, offset=0, sample=(t + 3) * 1600)
        self.assertEqual(self.edit(cues=[cue])["music"]["events"][0]["actual"], t + 3)
        for bad in [
            dict(cue, event=5),
            dict(cue, confirmed=False),
            dict(cue, shot="missing"),
            dict(cue, confidence=2),
            dict(cue, sample=10**9),
        ]:
            with self.assertRaises(ValueError):
                self.edit(cues=[bad])

    def test_stale(self):
        for change in [
            {"origin": -1},
            {"revision": 1},
            {"fps": "24"},
            {"rights": ""},
            {"source": dict(self.sheet["source"], sha256="bad")},
        ]:
            with self.assertRaises(ValueError):
                self.edit(**change)

    def test_clock(self):
        self.assertEqual(mc.frame(48000 * 1001, 48000, Fraction(30000, 1001)), 30000)

    def test_gate(self):
        run = Run(self.home, "test")
        run.start("cut", "edit", edition="portable", editorial=True, music="music-led")
        run.step("brief", "ok")
        run.step("discover", "ok")
        with self.assertRaises(ValueError):
            run.step("shape", "ok", story=self.base)
        r = self.edit()
        run.step("shape", "ok", story=r)
        for cues in [None, dict(self.sheet, origin=1)]:
            with self.assertRaises(ValueError):
                run.step("spot", "ok", cues=cues)
        run.step("spot", "ok", cues=self.sheet)
        run.step("edit", "ok", picture_rows=picture(r))
        with patch("color_pipeline.require_ready"):
            run.step("finish", "ok")
            run.step("review", "again", "revise")
        self.assertEqual(json.loads(run.state.read_text())["phase"], "shape")

    def test_analysis(self):
        import numpy as np

        x = np.zeros((2, 48000 * 5))
        x[:, ::24000] = 1
        cues = mc.suggest(x, 48000)
        self.assertGreater(len(cues), 5)
        self.assertTrue(all(c["role"] == "onset" and not c["confirmed"] for c in cues))
        self.assertEqual(
            mc.tempo([0, 24000, 48000, 60000, 72000], 48000), [120, 120, 240, 240]
        )
        self.assertEqual(mc.suggest(np.zeros_like(x), 48000), [])

    def test_audio_independent(self):
        import numpy as np

        x = np.random.default_rng(3).normal(size=(2, 48000 * 4))
        self.assertTrue(mc.sync(x, x / 2, 48000)["passed"])
        self.assertFalse(mc.sync(x, np.roll(x, 1600, axis=1), 48000)["passed"])
        y = x.copy()
        y[:, -48000:] = np.roll(y[:, -48000:], 3200, axis=1)
        self.assertFalse(mc.sync(x, y, 48000)["passed"])
        self.assertFalse(mc.sync(x * 0, x * 0, 48000)["passed"])

    def test_review(self):
        r = self.edit()
        t = r["joins"][0]["frame"]
        observed = [j["frame"] for j in r["joins"]]
        qc = mc.assess(r, observed, [t, t + 15])
        self.assertEqual(qc["unconfirmed_hits"], [t + 15])
        self.assertFalse(qc["missed"])
        observed[0] += 4
        self.assertTrue(mc.assess(r, observed, [])["missed"])
        self.assertTrue(mc.assess(r, [], [])["unresolved"])

    def test_voice_overlap_and_rhythm(self):
        cue = self.sheet["cues"][0]
        r = self.edit(
            cues=[
                cue,
                {
                    "sample": 1600,
                    "end": 16000,
                    "role": "vocal",
                    "confidence": 0.9,
                    "confirmed": True,
                },
            ],
            voices=[[4, 20]],
        )
        self.assertEqual(r["music"]["voice_conflicts"], [[4, 10]])
        self.assertTrue(
            mc.rhythm([10, 20, 30, 40, 50], [10, 20, 30, 40, 50], 60)["mechanical_risk"]
        )
        self.assertFalse(
            mc.rhythm([10, 40], [10, 20, 30, 40, 50], 60)["mechanical_risk"]
        )
        with self.assertRaises(ValueError):
            self.edit(voices=[[90, 80]])

    def test_constraints_and_replay(self):
        from story_cut import verify

        cue = dict(self.sheet["cues"][0], sample=1600, offset=0)
        r = self.edit(cues=[cue])
        self.assertEqual(picture(r), picture(self.base))
        self.assertTrue(r["music"]["holds"])
        r["music"]["origin"] += 1
        with self.assertRaises(ValueError):
            verify(r, picture(r))

    def test_regional_false_positives(self):
        import numpy as np

        x = np.zeros((2, 48000 * 3))
        x[:, [3200, 24000, 98000]] = 1
        c = mc.suggest(x, 48000)
        self.assertEqual(len(c), 3)
        self.assertFalse(any(m["confirmed"] for m in c))
        for m in c:
            with self.assertRaises(ValueError):
                self.edit(
                    cues=[
                        dict(
                            m,
                            confirmed=True,
                            shot=self.sheet["cues"][0]["shot"],
                            event="cut",
                            offset=0,
                            tolerance=1,
                        )
                    ]
                )

    def test_draft(self):
        sheet = mc.draft(self.path, "30", 360, 4800, "music-led", 2, "test")
        self.assertEqual(sheet["revision"], 2)
        self.assertEqual(sheet["origin"], 4800)
        self.assertEqual(sheet["cues"], [])
        self.assertEqual(sheet["source"], self.sheet["source"])
        with self.assertRaises(ValueError):
            mc.draft(self.path, "30", 360, 480000, "music-led", 2, "test")

    def test_approved_stem_beats_a_shared_bad_reference(self):
        import numpy as np
        import test_playback

        from av_critic import inspect
        from playback import verify

        # A direct 87-frame proof with a single target and the same music on both sides.
        rows = [dict(self.rows[i], protect=[5, 10]) for i in (0, 2, 4)]
        spec = dict(self.spec, frames=87, treatment="chronological")
        x = np.zeros((139200, 2), dtype="<i2")
        for i in (6000, 72000, 130000):
            x[i : i + 1200] = 19660
        with wave.open(str(self.path), "wb") as w:
            w.setparams((2, 2, 48000, 0, "NONE", ""))
            w.writeframes(x.tobytes())
        cue = dict(self.sheet["cues"][0], shot="2", sample=24 * 1600, offset=0)
        sheet = dict(self.sheet, cues=[cue], source=mc.source(self.path))
        report = plan(rows, dict(spec, music=sheet))
        good = self.home / "good.mov"
        bad = self.home / "bad.mov"
        ref = self.home / "ref.mov"
        test_playback.movie(good)
        test_playback.movie(bad, delay=1600)
        test_playback.movie(ref, delay=1600)
        verify(bad, 30, 87, ref)
        self.assertTrue(inspect(good, music_story=report)["music"]["passed"])
        self.assertFalse(inspect(bad, music_story=report)["music"]["passed"])

    def test_bad_sheet_and_invalid_observation(self):
        for field in ("origin", "cues", "fps", "source"):
            sheet = self.sheet.copy()
            del sheet[field]
            with self.assertRaises(ValueError):
                plan(self.rows, dict(self.spec, music=sheet))
        cue = self.sheet["cues"][0]
        with self.assertRaises(ValueError):
            self.edit(cues=[dict(cue, target=1, frame=1)])
        with self.assertRaises(ValueError):
            self.edit(cues=[dict(cue, shot=self.base["shots"][0]["id"])])
