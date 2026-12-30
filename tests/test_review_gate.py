import json
import tempfile
import unittest
from pathlib import Path

import review_gate as rg


class Review(unittest.TestCase):
    def setUp(self):
        self.data = {
            k: [{"sources": [k], "control": [[3, 3, 3]], "candidate": [[4, 4, 4]]}]
            for k in ("fixed", "unseen")
        }

    def test_promotion(self):
        self.assertTrue(rg.evaluate(self.data, True)["eligible"])
        self.assertFalse(rg.evaluate(self.data, False)["eligible"])
        self.data["unseen"][0]["candidate"] = [[5, 2, 5]]
        self.assertFalse(rg.evaluate(self.data, True)["eligible"])

    def test_target_tie_and_missing(self):
        r = self.data["fixed"][0]
        r["control"] = [[4, 4, 4]]
        self.assertFalse(rg.evaluate(self.data, True)["eligible"])
        r.update(control=[[2, 2, 2]], candidate=[[3, 3, 3]])
        self.assertFalse(rg.evaluate(self.data, True)["eligible"])
        r["candidate"] = []
        with self.assertRaises(ValueError):
            rg.evaluate(self.data, True)

    def test_overlap_and_invalid(self):
        self.data["unseen"][0]["sources"] = ["fixed"]
        with self.assertRaises(ValueError):
            rg.evaluate(self.data, True)
        self.data["unseen"][0].update(sources=["other"], candidate=[[True, 4, 4]])
        with self.assertRaises(ValueError):
            rg.evaluate(self.data, True)

    def test_file_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "cut").write_text("a")
            lock = rg.snapshot(root, ["cut"])
            rg.verify(root, lock)
            (root / "cut").write_text("b")
            with self.assertRaises(ValueError):
                rg.verify(root, lock)
            with self.assertRaises(ValueError):
                rg.snapshot(root, ["../cut"])

    def test_feedback(self):
        a = {"continuity": 1, "response": 0, "progression": 0, "return": 0}
        b = {**a, "continuity": 0}
        pairs = [{"a": a, "b": b}] * 2
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "votes.json"
            with self.assertRaises(ValueError):
                rg.record(pairs, ["a"], p)
            self.assertFalse(p.exists())
            rg.record(pairs, ["B", "tie"], p)
            self.assertEqual(json.loads(p.read_text())[0]["winner"], "b")
            with self.assertRaises(FileExistsError):
                rg.record(pairs, ["a", "b"], p)

    def test_blind_pack(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for i in [0, 1]:
                (p / f"{i}.mp4").write_bytes(bytes([i]))
                (p / f"{i}.json").write_text(
                    json.dumps({"temporal": {"signature": {"response": i}}})
                )
            dest = p / "pack"
            pairs = [[p / "0.mp4", p / "0.json", p / "1.mp4", p / "1.json"]]
            rg.prepare(pairs, dest)
            key = json.loads((dest / "key.json").read_text())[0]
            for side in "AB":
                self.assertEqual(
                    (dest / "screen" / f"01{side}.mp4").read_bytes()[0],
                    key[side.lower()]["response"],
                )
            with self.assertRaises(FileExistsError):
                rg.prepare(pairs, dest)
