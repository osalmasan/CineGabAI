import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import qwen_review as qr
import scene_craft as craft
import scene_director as director


class Observations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.lib = Path(temp.name)
        self.row = {"name": "secret.mov", "tags": {"street"}, "groups": {"place"}}
        self.frames = np.zeros((5, 54, 96, 3), dtype=np.uint8)
        self.good = json.dumps(["train", "person", "walking", "wide"])

    def observe(self, notes=None):
        return qr.observe(
            self.lib, [self.row], [self.frames], notes or {}, advanced=True
        )

    def test_visual_only_and_cache(self):
        with patch.object(qr, "infer", return_value=([self.good], {})) as call:
            self.assertEqual(self.observe()["status"], "observed")
            self.assertIn("transit", self.row["groups"])
            self.assertIn("street", self.row["tags"])
            self.assertEqual(self.row["framing"], "unknown")
            self.assertEqual(self.observe()["status"], "cached")
            self.assertEqual(call.call_count, 1)
            self.assertNotIn("secret.mov", str(call.call_args))
            self.frames[2] += 100
            self.observe()
            self.assertEqual(call.call_count, 2)

    def test_never_accept_editing_or_injected_text(self):
        for bad in [
            '{"choice":2}',
            '["train","cut"]',
            '["happy"]',
            '["a name"]',
            '["wide","closeup"]',
            "[1]",
            "broken",
        ]:
            with (
                self.subTest(bad=bad),
                patch.object(qr, "infer", return_value=([bad], {})),
            ):
                self.assertEqual(self.observe()["status"], "fallback")
                self.assertEqual(self.row["tags"], {"street"})

    def test_notes_take_priority(self):
        with patch.object(qr, "infer") as call:
            self.assertEqual(
                self.observe({"secret.mov": {"street"}})["status"], "skipped"
            )
            call.assert_not_called()

    def test_cache_cannot_follow_external_directory(self):
        target = self.lib / "unrelated"
        target.mkdir()
        (self.lib / "observations").symlink_to(target, target_is_directory=True)
        with patch.object(qr, "infer", return_value=([self.good], {})):
            self.assertEqual(self.observe()["status"], "fallback")
        self.assertFalse(list(target.iterdir()))

    def test_unavailable(self):
        for err in [FileNotFoundError(), TimeoutError()]:
            with patch.object(qr, "infer", side_effect=err):
                self.assertEqual(self.observe()["status"], "fallback")
                self.assertEqual(self.row["tags"], {"street"})

    def test_wrong_batch_size_does_not_shift_labels(self):
        with patch.object(qr, "infer", return_value=([self.good, self.good], {})):
            self.assertEqual(self.observe()["status"], "fallback")
            self.assertNotIn("train", self.row["tags"])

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
                qr.infer([b"png"])
            run.assert_not_called()

    def test_lock(self):
        for kw in [{"outline": True}, {"take": 1}]:
            with self.assertRaisesRegex(ValueError, "qwen"):
                director.plan(None, [], [], "discovery", qwen=True, **kw)

    def test_director_connects_subjects_without_identity_assumptions(self):
        a = {"framing": "wide", "visible": {"street", "person"}}
        b = {"framing": "closeup", "visible": {"street", "sign"}}
        c = {"framing": "medium", "visible": {"person", "food"}}
        for i, shot in enumerate((a, b, c)):
            shot.update(groups=set(), finger=np.full((9, 12), i * 50))
        self.assertGreater(craft.join(a, b), 0)
        self.assertLess(craft.join(a, a), 0)
        self.assertEqual(craft.join(a, c), 0)
        self.assertEqual(craft.join(a, {}), 0)
