import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import scene_critic as critic
import scene_director as sc
import visual_learning as v


class Scenes(unittest.TestCase):
    def test_moments(self):
        samples = [
            [i, i / 4, 30 if i in (9, 36) else 1, *([80] * 27)] for i in range(44)
        ]
        events = [{"seconds": 4, "until": 5}]
        result = sc.moments({"samples": samples, "events": events, "duration": 11})
        self.assertTrue(any(abs(t[0] - 2.25) < 0.6 for t in result))
        self.assertTrue(any(abs(t[0] - 9) < 0.6 for t in result))
        self.assertTrue(all(not 3.6 < t[0] < 5.4 for t in result))

    def test_rhythm(self):
        for n, total in [(3, 150), (4, 180), (7, 360), (12, 900)]:
            lengths = sc.allocate([1] * (n - 1) + [2], [120] * n, total, [])
            self.assertEqual(sum(lengths), total)
            self.assertGreater(lengths[-1], lengths[0])
        self.assertIsNone(sc.allocate([1] * 3, [30] * 3, 150, []))
        self.assertEqual(sc.allocate([1, 1, 1], [90] * 3, 150, [53, 101]), [53, 48, 49])

    def test_critique(self):
        a = np.zeros((90, 54, 96), dtype="f")
        a[:30] = 140
        a[30:60] = 44
        a[60:] = 150
        flags = critic.inspect(a, [30] * 3)
        self.assertIn("lighting bounce", [x[1] for x in flags])
        self.assertIn("repeated view", [x[1] for x in critic.inspect(a * 0, [30] * 3)])
        self.assertRaises(ValueError, critic.inspect, a, [30, 30])

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            clips = []
            for i in range(5):
                a = np.zeros((120, 108, 192, 3), np.uint8) + 60 + i * 25
                for j in range(len(a)):
                    a[j, :, j // 2 : 65 + j // 2, i % 3] = 170
                clips.append(root / f"{i}.mp4")
                v.encode(clips[-1], a)
            tags = root / "tags.json"
            tags.write_text(
                '{"0.mp4":["market"],"1.mp4":["vendor"],"2.mp4":["cooking"],"3.mp4":["food"],"4.mp4":["people","food"]}'
            )
            refs = [
                {
                    "id": "ref",
                    "events": [
                        {
                            "kind": "cut",
                            "start": i,
                            "seconds": i / 30,
                            "anchors": [[85] * 27, [130] * 27],
                        }
                        for i in (3, 42, 77)
                    ],
                }
            ]
            with patch(
                "visual_editor.rectangles", side_effect=lambda x: [None] * len(x)
            ):
                with patch("scene_director.render", side_effect=AssertionError):
                    plan = sc.plan(
                        root / "lib",
                        refs,
                        clips,
                        "discovery",
                        tags,
                        emotion="warmth",
                        outline=True,
                    )
                self.assertTrue(1 <= len(plan["directions"]) <= 3)
                selected = sc.plan(
                    root / "lib",
                    refs,
                    clips,
                    "discovery",
                    tags,
                    emotion="warmth",
                    take=1,
                )
                self.assertEqual(
                    [s["name"] for s in selected["shots"]],
                    [s[0] for s in plan["directions"][0]["shots"]],
                )
                self.assertEqual(
                    selected["story"]["idea"], plan["directions"][0]["idea"]
                )
                r = sc.plan(
                    root / "lib",
                    refs,
                    clips,
                    "discovery",
                    tags,
                    None,
                    root / "draft",
                    "warmth",
                    6,
                    None,
                )
                self.assertEqual(sum(r["frames"]), 180)
                self.assertNotIn("story", r)
                self.assertEqual(len({s["id"] for s in r["shots"]}), len(r["shots"]))
                self.assertGreaterEqual(len(r["passes"]), 2)
                self.assertTrue((root / "draft" / "scene.mp4").exists())
                self.assertRaises(
                    FileExistsError,
                    sc.plan,
                    root / "lib",
                    refs,
                    clips,
                    "discovery",
                    tags,
                    None,
                    root / "draft",
                    "warmth",
                    6,
                    None,
                )

    def test_guards(self):
        self.assertEqual(
            sc.plan(None, [], [Path(str(i)) for i in range(3)], "journey")["status"],
            "need two cuts in one reference",
        )
        for n in (4, 31, float("nan")):
            self.assertRaises(
                ValueError, sc.plan, None, [], [1, 2, 3], "journey", seconds=n
            )

    def test_links(self):
        a = {
            "obs": {"move": [0, 0]},
            "groups": {"place"},
            "tags": {"beach"},
            "finger": np.zeros(4),
            "color": np.zeros(3),
            "light": 70,
            "face": 0,
            "detail": 4,
        }
        with patch(
            "visual_learning.judge_shots", return_value={"penalty": 0, "flags": []}
        ):
            repeat = sc.relation(a, a)
            change = sc.relation(a, dict(a, face=0.1, finger=np.ones(4) * 60))
        self.assertLess(repeat[0], change[0])
        self.assertIn("scale change", change[1])
