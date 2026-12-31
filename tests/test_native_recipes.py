import unittest
import re
import subprocess
from pathlib import Path
from fusion_director import build, duration, RECIPES, ramp_times


class NativeRecipes(unittest.TestCase):
    def test_cutout(self):
        graph = build("frozen-cutout", ["a", "b"], "matte", start=100)
        self.assertEqual(graph.count(" = TimeStretcher {"), 2)
        self.assertEqual(graph.count("SourceTime = Input { Value = 109 }"), 2)
        self.assertIn("[105] = { 1,", graph)
        self.assertIn("[106] = { 0,", graph)
        self.assertIn("r1+r2", graph)

    def test_flicker(self):
        g = build("subject-flicker", ["a"], "mask")
        self.assertEqual(g.count(" = Loader {"), 2)
        self.assertIn('EffectMask = Input { SourceOp = "Subject"', g)
        self.assertIn("PulseWhite = Background", g)
        with self.assertRaises(ValueError):
            build("subject-flicker", ["a", "b"], "mask")

    def test_ramp(self):
        for fps in (24, 25, 29.97, 30, 60):
            n = duration("speed-ramp", fps)
            a, b = ramp_times(n)
            self.assertEqual((a[0], b[-1]), (0, n - 1))
            for times in [a, b]:
                self.assertTrue(all(0 <= v < n for v in times))
                self.assertTrue(all(x < y for x, y in zip(times, times[1:])))
            self.assertGreater(a[-1] - a[-2], 2)
            self.assertAlmostEqual(a[1] - a[0], 1, places=2)
            self.assertEqual(
                build("speed-ramp", ["a", "b"], fps=fps).count(" = TimeStretcher {"), 2
            )

    def test_grid(self):
        for cols in (3, 5):
            for cadence in (1, 2):
                g = build(
                    "tile-wipe", ["a", "b"], columns=cols, cadence=cadence, fps=24
                )
                self.assertEqual(g.count(" = RectangleMask {"), cols * 3)
                self.assertEqual(
                    g.count('Foreground = Input { SourceOp = "Incoming"'), cols * 3 + 1
                )
                arrivals = sorted(
                    int(x)
                    for x in re.findall(
                        r"Tile\d+Blend = BezierSpline .*?\[(\d+)\] = \{ 1,", g
                    )
                )
                self.assertEqual(len(arrivals), cols * 3)
                self.assertEqual(
                    arrivals, list(range(arrivals[0], arrivals[-1] + 1, cadence))
                )
                self.assertLess(arrivals[-1], duration("tile-wipe", 24) - 1)
        with self.assertRaises(ValueError):
            build("tile-wipe", ["a", "b"], cadence=3)

    def test_strips_and_cli(self):
        self.assertEqual(len(RECIPES), 14)
        g = build("strip-reveal", ["a", "b"])
        self.assertEqual(g.count(" = RectangleMask {"), 2)
        self.assertIn("Strip0Width", g)
        self.assertIn("Strip1Width", g)
        cli = Path(__file__).resolve().parents[1] / "cinegabai"
        self.assertIn(
            "strip-reveal",
            subprocess.check_output([cli, "fusion", "--help"], text=True),
        )
