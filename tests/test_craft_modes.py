import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import qwen_review as qr
import scene_director as director


class Modes(unittest.TestCase):
    def test_exclusive(self):
        for branch in ("composition", "progression", "grounding", "variety"):
            self.assertEqual(director.craft_features(False, branch), {branch})
        self.assertEqual(director.craft_features(False, None), set())
        self.assertEqual(len(director.craft_features(True, None)), 4)
        for both, mode in [(True, "progression"), (False, "invalid")]:
            with self.assertRaises(ValueError):
                director.craft_features(both, mode)

    def test_grounding_needs_observer(self):
        with self.assertRaisesRegex(ValueError, "qwen"):
            director.plan(None, [], [], "discovery", craft_only="grounding")

    def test_grounding_keeps_standard_scale(self):
        row = {"name": "sample", "tags": {"street"}, "groups": {"city"}}
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(
                qr,
                "infer",
                side_effect=[(['["wide","crowd"]'], {}), (['["waterfall"]'], {})],
            ),
            patch.object(qr.craft, "framing", side_effect=AssertionError),
        ):
            qr.observe_subjects(
                Path(d), [row], [np.zeros((5, 54, 96, 3), dtype=np.uint8)], {}
            )
        self.assertEqual(row["framing"], "wide")
        self.assertEqual(row["visible"], {"waterfall"})
        self.assertNotIn("crowd", row["tags"])

    def test_unknown_framing_does_not_imply_scale_change(self):
        a = {"visible": {"train"}, "framing": "wide"}
        self.assertEqual(director.visual_link(a, {"visible": {"train"}}), 0)
