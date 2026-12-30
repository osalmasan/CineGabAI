import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import cinema
import review_gate


class Cinema(unittest.TestCase):
    def test_standards(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "style"
            for a in [False, 1, "yes"]:
                p.write_text(json.dumps({"approved": a, "standards": ["diary"]}))
                with self.assertRaises(ValueError):
                    cinema.profile(p)
            p.write_text(
                json.dumps({"approved": True, "standards": ["diary", "rhythm"]})
            )
            self.assertEqual(cinema.profile(p), ["diary", "rhythm"])

    def test_gate(self):
        rows = [
            {
                "obscured": False,
                "detail": 4,
                "light": 100,
                "cap": 45,
                "name": "a",
                "seconds": 1,
            }
        ]
        rows += [
            {**rows[0], k: v}
            for k, v in (("obscured", True), ("light", 252), ("detail", 0), ("cap", 10))
        ]
        rejected = []
        self.assertEqual(cinema.screen(rows, rejected), rows[:1])
        self.assertEqual(len(rejected), 4)

    def test_motive(self):
        a = {
            "groups": {"place"},
            "tags": {"temple"},
            "light": 110,
            "energy": 12,
            "finger": np.zeros((9, 12)),
        }
        self.assertIsNone(cinema.motive(a, a, "similar view"))
        self.assertIn(
            "temple", cinema.motive(a, {**a, "finger": a["finger"] + 30}, "echo temple")
        )
        self.assertIsNone(
            cinema.motive(a, {**a, "tags": set(), "groups": set()}, "contrast")
        )

    def test_seven(self):
        data = {
            s: [{"sources": [s], "control": [[3] * 7], "candidate": [[4] * 7]}]
            for s in ["fixed", "unseen"]
        }
        self.assertTrue(review_gate.evaluate(data, True)["eligible"])
        data["fixed"][0]["candidate"][0][-1] = 2
        self.assertFalse(review_gate.evaluate(data, True)["eligible"])
        data["fixed"][0]["candidate"] = [[4] * 3]
        with self.assertRaises(ValueError):
            review_gate.evaluate(data, True)

    def test_audio_offsets_and_length(self):
        import wave

        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            with wave.open(str(folder / "select.wav"), "wb") as f:
                f.setparams((2, 2, 48000, 0, "NONE", "NONE"))
                f.writeframes(np.repeat(np.arange(6400, dtype="<i2"), 2).tobytes())
            result = {"shots": [{"name": "select.mp4", "start": 1 / 30}], "frames": [2]}
            x = cinema.mix(result, folder)
            self.assertEqual(x.shape, (2, 3200))
            self.assertEqual(x[0, 1000] * 32768, 2600)
            self.assertEqual(x[1, -1], 0)
            result["frames"] = [4]
            with self.assertRaises(ValueError):
                cinema.mix(result, folder)

    def test_unmotivated_cut_blocks_concept(self):
        a = {"groups": {"place"}, "tags": set(), "energy": 0, "light": 100}
        self.assertFalse(
            cinema.shortlist(
                [(1, [a, a], [], [("similar view", [])], [30, 30])], ["diary"], {}
            )[0]
        )
