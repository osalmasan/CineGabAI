import tempfile
import unittest
from pathlib import Path

import numpy as np

import scene_director as director
import visual_learning as visual


class Continuity(unittest.TestCase):
    def test_bounds(self):
        s = {"seconds": 2, "lo": 0, "hi": 4, "cue": "gesture settles", "settle": 0}
        starts = director.slips(s, 45)
        self.assertTrue(starts)
        self.assertTrue(all(x <= 1.64 and x + 1.5 >= 2.36 for x in starts))
        self.assertFalse(director.slips({**s, "lo": 1, "hi": 2.5}, 45))

    def test_decoded_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = {}
            rows = []
            for i in range(3):
                path = root / f"{i}.mp4"
                texture = np.random.default_rng(i).integers(
                    0, 170, (108, 192, 3), dtype=np.uint8
                )
                frames = np.repeat((texture + 35)[None], 120, 0)
                if i == 2:
                    frames[76:83, 15:94, 25:166] = 120
                visual.encode(path, frames)
                sources[i] = path
                rows.append(
                    {
                        "id": i,
                        "name": path.name,
                        "index": i,
                        "lo": 0.04,
                        "hi": 3.88,
                        "seconds": 2,
                        "shape": "wide",
                        "groups": {"place"},
                        "settle": 0,
                        "cue": None,
                    }
                )
            result = director.revise(
                root, [(10, rows, ["place"] * 3, [], [45] * 3)], sources
            )
            self.assertTrue(result["passes"][0]["issues"])
            self.assertEqual(result["selected"], 2)
            self.assertEqual([s["id"] for s in result["shots"]], [0, 1, 2])
            self.assertLess(result["shots"][-1]["start"], 1.25)
            self.assertFalse(result["passes"][1]["issues"])
            self.assertEqual(
                (root / "scene.mp4").read_bytes(), (root / "pass-2.mp4").read_bytes()
            )

    def test_new_render_warning_blocks_promotion(self):
        from unittest.mock import patch

        seq = [
            {"name": str(i), "index": i, "groups": {"place"}, "cue": None}
            for i in range(3)
        ]
        choice = (10, seq, [], [], [35] * 3)
        fixed = (10, list(seq), [], [], [35] * 3)

        def render(path, *args):
            path.write_text(path.name)
            return seq

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(director, "render", render),
            patch.object(director, "repair", return_value=fixed),
            patch.object(
                director.critic,
                "review",
                side_effect=[[(2, "possible obstruction")], [(0, "motion break")]],
            ),
        ):
            result = director.revise(Path(tmp), [choice], {})
            self.assertEqual(result["selected"], 1)
            self.assertEqual(result["repair"], "review original")
            self.assertEqual((Path(tmp) / "scene.mp4").read_text(), "pass-1.mp4")

    def test_partial_edge_block_is_not_a_fix(self):
        # A featureless center can remain at either edit boundary after a slip.
        rng = np.random.default_rng(42)
        frames = rng.uniform(40, 160, (60, 54, 96)).astype("f")
        for count in (1, 4, 7):
            damaged = frames.copy()
            damaged[:count, 8:46, 15:81] = 91
            for part in (damaged, damaged[::-1]):
                self.assertIn("possible obstruction", director.critic.visibility(part))
                self.assertIn(
                    "possible obstruction", director.critic.visibility(part * 0.25)
                )
        self.assertFalse(director.critic.visibility(damaged[:1]))

    def test_blockage_shifted_inside_window_still_counts(self):
        low = np.broadcast_to(np.linspace(50, 110, 96), (60, 54, 96)).copy()
        low[1:8, 8:46, 15:81] = 82
        self.assertIn("possible obstruction", director.critic.visibility(low))
