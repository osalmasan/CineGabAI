import unittest

import numpy as np

import scene_critic as critic
import scene_director as sc


class Payoff(unittest.TestCase):
    def test_visibility(self):
        frames = np.random.default_rng(4).uniform(20, 200, (24, 54, 96)).astype("f")
        self.assertFalse(critic.visibility(frames))
        frames[-7:, 10:44, 20:76] = 60
        self.assertIn("possible obstruction", critic.visibility(frames))
        frames[-7:] = 60
        self.assertIn("detail loss", critic.visibility(frames))
        self.assertFalse(critic.visibility(frames[-6:]))

    def test_gesture(self):
        hand = {"before": 0.05, "after": 0.038, "tail": 0.003}
        self.assertEqual(sc.cue({"hand": hand}), "gesture settles")
        self.assertEqual(sc.cue({"hand": dict(hand, tail=0.05)}), "unfinished gesture")
        self.assertFalse(sc.cue({"motion": {"velocity": [0.3, 0.1]}}))

    def test_ending(self):
        setup = {"groups": {"place", "water"}, "cue": None}
        wave = {"groups": {"people"}, "cue": "gesture settles"}
        self.assertEqual(sc.arc([setup, wave, setup])[0], "return")
        self.assertGreater(
            sc.arc([setup, wave, setup])[1],
            sc.arc([setup, setup, wave | {"cue": "unfinished gesture"}])[1],
        )
        self.assertEqual(
            sc.consequence(
                {"groups": {"action", "food"}}, {"groups": {"food", "detail"}}
            ),
            "preparation to food",
        )
        self.assertFalse(sc.consequence({"groups": {"action"}}, wave))

    def test_distinct_ending_stays_an_alternate(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        rows = [
            {"index": i, "name": str(i), "groups": {tag}, "cue": None}
            for i, tag in enumerate(["water", "people", "water", "detail", "people"])
        ]
        choices = [
            (score, [rows[i] for i in order], [], [], [50] * 3)
            for score, order in [(20, [0, 1, 2]), (19, [0, 4, 2]), (16, [3, 0, 1])]
        ]

        def render(path, seq, *args):
            path.write_text(seq[-1]["name"])
            return seq

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(sc, "render", render),
            patch.object(sc, "repair", return_value=None),
            patch.object(
                critic, "review", side_effect=[[(2, "possible obstruction")], []]
            ),
        ):
            result = sc.revise(Path(d), choices, {})
            self.assertEqual(result["selected"], 1)
            self.assertEqual(
                [p["structure"] for p in result["passes"]], ["return", "encounter"]
            )
            self.assertEqual((Path(d) / "scene.mp4").read_text(), "2")
