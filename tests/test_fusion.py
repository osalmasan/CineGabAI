import unittest
import re
from fusion_director import build, RECIPES


class FusionTest(unittest.TestCase):
    def test_all(self):
        self.assertEqual(len(RECIPES), 14)
        for name, (n, count, side) in RECIPES.items():
            graph = build(
                name,
                [
                    f"/tmp/s{i}/p0000.png"
                    for i in range(1 if name == "subject-flicker" else count + 2)
                ],
                "/tmp/m0000.png" if side else None,
                640,
                360,
                30,
            )
            self.assertIn("TravelResult = Merge", graph)
            self.assertEqual(
                graph.count(" = Loader {"),
                count + 2 + bool(side) - (name == "subject-flicker"),
            )
            self.assertEqual("BitmapMask" in graph, bool(side))
            self.assertIn("BezierSpline", graph)
            self.assertFalse(
                set(re.findall(r'SourceOp = "(\w+)"', graph))
                - set(re.findall(r"(\w+) = \w+ {", graph))
            )
            self.assertNotIn("MediaOut", graph)

    def test_invalid_inputs(self):
        for recipe, plates, matte in [
            ("mosaic", ["a", "b"], "mask"),
            ("carry", ["a", "b"], None),
            ("smear", ["a", "b"], "mask"),
        ]:
            with self.assertRaises(ValueError):
                build(recipe, plates, matte)

    def test_center_reveal_waits_for_panels(self):
        graph = build("triptych", ["a", "b", "left", "right"], start=100)
        line = next(s for s in graph.splitlines() if s.startswith("OpenCentreBlend ="))
        self.assertIn("[152] = { 0,", line)
        self.assertIn("[153] = { 1,", line)
        self.assertIn("GlobalStart = 100, GlobalEnd = 162", graph)

    def test_sequence(self):
        from PIL import Image
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from fusion_director import sequence

        with TemporaryDirectory() as d:
            p = Path(d) / "p0000.png"
            Image.new("RGB", (8, 4)).save(p)
            self.assertEqual(sequence(d, 1, (8, 4)), p.resolve())
            with self.assertRaises(ValueError):
                sequence(d, 1, (8, 4), True)
            with self.assertRaises(FileNotFoundError):
                sequence(d, 2, (8, 4))
