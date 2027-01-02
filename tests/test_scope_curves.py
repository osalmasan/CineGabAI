import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts")
)
import false_color as fc


class Diagnostics(unittest.TestCase):
    def read(self, rgb, **options):
        with patch.object(fc, "precision_read", return_value=rgb):
            result = fc.check(dict(tiff="x", rec709_g24=True, **options))
        json.dumps(result, allow_nan=False)
        return result["scopes"]

    def test_signal_position_and_channel_limits(self):
        rgb = np.zeros((16, 32, 3), np.uint16)
        rgb[:, 16:] = 65535
        scopes = self.read(rgb)
        self.assertEqual(scopes["source"], "render_estimate")
        self.assertEqual(scopes["histogram_y"], [256] + [0] * 8 + [256])
        self.assertEqual(scopes["waveform_y_pct"][0], [0] * 3)
        self.assertEqual(scopes["waveform_y_pct"][-1], [100] * 3)
        frame = scopes["regions"]["frame"]
        self.assertEqual(frame["floor_rgb"], [256] * 3)
        self.assertEqual(frame["ceiling_rgb"], [256] * 3)
        self.assertIsNone(frame["angle_deg"])
        self.assertEqual(sum(frame["hue_counts"]), 0)
        self.assertIsNone(frame["y_by_chroma"][2])

    def test_opponents_and_isolated_patch(self):
        rgb = np.zeros((16, 32, 3), np.uint16)
        rgb[:, :16, 0] = 65535
        rgb[:, 16:, 1:] = 65535
        regions = self.read(rgb, regions={"cloth": [0, 0, 16, 16]})["regions"]
        self.assertEqual(sorted(regions["frame"]["hue_counts"])[-2:], [256] * 2)
        self.assertIsNone(regions["frame"]["angle_deg"])
        patch = regions["cloth"]
        self.assertAlmostEqual(patch["angle_deg"], 102.9, places=1)
        self.assertEqual(patch["parade_rgb_pct"][0], [100] * 3)
        self.assertAlmostEqual(patch["y_by_chroma"][-1], 21.26)
        self.assertGreater(patch["chroma_by_y"][1], 0.5)
