import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import qwen_review as qr
import scene_director as director


def draft(order, score=10):
    return (
        score,
        [{"id": i, "shape": "wide", "seconds": 1} for i in order],
        [],
        [],
        [50] * len(order),
    )


class Review(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.lib = Path(temp.name)
        self.choices = [
            draft("abc"),
            draft("abc", 9),
            draft("bca", 8),
            draft("cab", -20),
        ]

    def review(self, emotion="wonder"):
        with patch.object(
            qr,
            "board",
            side_effect=lambda drafts, _: Image.new(
                "RGB", (64, 64), "red" if drafts[0][1][0]["id"] == "a" else "blue"
            ),
        ):
            return qr.review(self.lib, self.choices, {}, "discovery", emotion)

    def test_valid_decision_and_cache(self):
        with patch.object(
            qr,
            "infer",
            side_effect=[
                (json.dumps({"choice": n, "evidence": "Path opens into sea."}), {})
                for n in (2, 1, 2, 1)
            ],
        ) as model:
            result, meta = self.review()
            self.assertEqual(result[0][1], self.choices[2][1])
            self.assertEqual(meta["status"], "selected")
            self.assertEqual(self.review()[1]["status"], "cached")
            self.assertEqual(model.call_count, 2)
            self.review("warmth")
            self.assertEqual(model.call_count, 4)
            self.assertEqual(self.choices[0], draft("abc"))

    def test_fail_closed(self):
        with patch.object(
            qr,
            "infer",
            side_effect=[
                ('{"choice":true,"evidence":"test"}', {}),
                ('{"choice":3,"evidence":"test"}', {}),
                ("junk", {}),
                FileNotFoundError(),
                TimeoutError(),
            ],
        ):
            for _ in range(5):
                choices, meta = self.review()
                self.assertEqual(choices, self.choices)
                self.assertEqual(meta["status"], "fallback")

    def test_lock(self):
        for kw in [{"outline": True}, {"take": 1}]:
            with self.assertRaisesRegex(ValueError, "qwen"):
                director.plan(None, [], [], "discovery", qwen=True, **kw)

    def test_single_order(self):
        with patch.object(qr, "infer") as model:
            self.assertEqual(
                qr.review(self.lib, self.choices[:2], {}, "discovery", None)[1][
                    "status"
                ],
                "single",
            )
            model.assert_not_called()

    def test_unverified_weights_never_launch(self):
        with (
            patch.object(qr, "HOME", self.lib),
            patch.object(qr.subprocess, "run") as run,
        ):
            for name in (
                "env/bin/python",
                "model/model.safetensors",
                "model/added_tokens.json",
            ):
                path = self.lib / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            with self.assertRaises(ValueError):
                qr.infer(b"png", "review")
            run.assert_not_called()

    def test_board_uses_actual_endpoints_and_bounded_columns(self):
        import numpy as np

        sequences = [draft("abcdefghi"), draft("ihgfedcba")]
        with (
            patch.object(director, "start_time", return_value=0),
            patch.object(
                director.visual,
                "window",
                return_value=np.ones((1, 18, 32, 3), dtype="uint8"),
            ) as frames,
        ):
            image = qr.board(sequences, {c: c for c in "abcdefghi"})
            self.assertLessEqual(image.width, 1400)
            self.assertEqual(image.height, 320)
            self.assertEqual(frames.call_args_list[0].args[0], "a")
            self.assertEqual(frames.call_args_list[5].args[0], "i")
            self.assertEqual(frames.call_count, 6)

    def test_cache_cannot_follow_external_directory(self):
        target = self.lib / "unrelated"
        target.mkdir()
        (self.lib / "qwen").symlink_to(target, target_is_directory=True)
        with patch.object(
            qr, "infer", return_value=('{"choice":2,"evidence":"Visible waves."}', {})
        ):
            self.assertEqual(self.review()[1]["status"], "fallback")
        self.assertFalse(list(target.iterdir()))

    def test_position_bias_preserves_director(self):
        with patch.object(
            qr, "infer", return_value=('{"choice":2,"evidence":"Wave."}', {})
        ):
            choices, meta = self.review()
            self.assertEqual(choices, self.choices)
            self.assertEqual(meta["status"], "unstable")
            self.assertEqual(self.review()[1]["status"], "unstable")

    def test_second_vote_missing(self):
        with patch.object(
            qr,
            "infer",
            side_effect=[('{"choice":2,"evidence":"Wave."}', {}), TimeoutError()],
        ):
            choices, meta = self.review()
            self.assertEqual(choices, self.choices)
            self.assertEqual(meta["status"], "fallback")
