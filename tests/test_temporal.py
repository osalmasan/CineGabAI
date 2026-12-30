import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import scene_director as sc
import temporal_direction as td


class Temporal(unittest.TestCase):
    def test_translation_and_release(self):
        a = np.random.default_rng(2).uniform(0, 255, (64, 64))
        movie = np.stack([np.roll(a, i, axis=1) for i in range(17)])
        times = np.linspace(0, 1.2, 17)
        self.assertEqual(td.measure(movie, times, {"person"}, "")["phase"], "hold")
        movie[6:10, 15:33, 12:28] = 255
        m = td.measure(movie, times, {"person"}, "face pause")
        self.assertTrue(m["response"])
        self.assertEqual(m["phase"], "release")
        self.assertFalse(td.measure(movie, times, set(), "")["response"])

    def test_cut(self):
        s = {
            "lo": 0,
            "hi": 3,
            "seconds": 1,
            "cue": "",
            "settle": 0,
            "temporal": {"peak": 1.4},
        }
        for x in [sc.start_time(s, 30), *sc.slips(s, 30)]:
            self.assertLessEqual(x, 0.84)
            self.assertGreaterEqual(x + 29 / 30, 1.55)

    def test_learning(self):
        a = td.signature([{"visible": ["boat"]}] * 2)
        b = td.signature([{"visible": ["person"]}] * 2)
        self.assertGreater(a["continuity"], b["continuity"])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "feedback"

            def learn(w):
                p.write_text(json.dumps([{"a": a, "b": b, "winner": w}]))
                return td.learn(p)["continuity"]

            self.assertEqual(learn("tie"), 0)
            self.assertLess(learn("b"), 0)
            self.assertGreater(learn("a"), 0)
            b["continuity"] = float("nan")
            with self.assertRaises(ValueError):
                learn("a")

    def test_story_progression_and_abstention(self):
        a = {"temporal": {"phase": "building", "motifs": ["boat"]}}
        b = {"temporal": {"phase": "release", "motifs": ["boat"], "response": True}}
        w = td.learn(None)
        self.assertGreater(td.score([a, b], "warmth", w), td.score([b, a], "warmth", w))
        self.assertEqual(td.signature([a, {}, b])["return"], 1)
        flat = np.zeros((17, 64, 64))
        self.assertEqual(
            td.measure(flat, np.linspace(0, 1, 17), {"face"}, "face pause")["phase"],
            "unknown",
        )
