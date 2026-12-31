"""Feed the existing measured render analyzer directly into the controller."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills/resolve-colorist/scripts"))
from camera_match import compare
from pipeline import add_review
from color_pipeline import proof


class BatchEvidence(unittest.TestCase):
    def test_measured_match_and_look(self):
        pixels = np.empty((6, 240, 240, 3), np.uint8)
        pixels[:] = np.linspace(3, 250, 240, dtype=np.uint8)[None, None, :, None]
        marks = []
        clips = {}
        for k, scene in enumerate(["day", "night", "day"]):
            frames = (k * 2, k * 2 + 1)
            marks.append(
                dict(
                    id=str(k),
                    scene=scene,
                    frames=2,
                    crop=[0, 0, 1, 1],
                    neutral_verified=True,
                    check=[[j, 122, 10, 1] for j in frames],
                    faces="none",
                    look_anchor=k != 2,
                    exposure_ref=dict(
                        name="pier", patches=[[j, 30, 30, 1] for j in frames]
                    ),
                )
            )
            clips[str(k)] = dict(
                id=str(k),
                group=scene,
                frames=2,
                anchor=str(k % 2),
                skin=False,
                passes={},
            )
        with tempfile.TemporaryDirectory() as tmp:
            for stage in ["match", "look"]:
                report = compare(pixels, pixels, marks, stage=stage, batch=True)
                add_review(report, marks)
                report["render_sha256"] = "a" * 64
                filename = Path(tmp) / (stage + ".json")
                filename.write_text(json.dumps(report))
                for i in clips:
                    row = dict(clip=i, source="render", frame=0)
                    proof(filename, stage, clips, row)
                    self.assertLess(row["waveform"][0], 10)
                    self.assertAlmostEqual(row["rgb"][0], row["rgb"][2])
                    clips[i]["passes"]["match" if stage == "match" else "post"] = row
            report["issues"].append([2, "neutral drift"])
            filename.write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                proof(filename, "look", clips, dict(clip="0"))
