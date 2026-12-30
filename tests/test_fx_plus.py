import tempfile
import unittest
from pathlib import Path

import numpy as np

import fx
import fx_plus as plus
from travel_agent import Run


class Advanced(unittest.TestCase):
    def test_reference(self):
        seq = np.zeros((15, 90, 90, 3), np.uint8)
        for i in range(9):
            y, x = divmod(i, 3)
            seq[i + 3 :, 30 * y : 30 * y + 30, 30 * x : 30 * x + 30] = 170
        study = plus.analyze(seq, 25)
        self.assertEqual(study["kind"], "grid")
        self.assertEqual(study["cells"], list(range(9)))
        self.assertEqual(plus.analyze(seq * 0, 25)["kind"], "uncertain")
        self.assertEqual(
            plus.analyze(np.concatenate([seq[:2], seq[-2:]]), 25)["kind"], "cut"
        )
        self.assertNotEqual(
            fx.page("grid", 21, 30, 640, 360),
            fx.page("grid", 21, 30, 640, 360, study=study),
        )

    def test_preferences(self):
        with tempfile.TemporaryDirectory() as d:
            for slug in ["first", "second"]:
                run = Run(Path(d), slug)
                run.start("proof", "plan")
                run.vote("transition", "grid", "flash")
            self.assertEqual(
                plus.select(["split", "grid"], [], Path(d))["pick"], "grid"
            )
            record = plus.select(["split", "grid"], ["grid", "grid", "clean"], Path(d))
            self.assertEqual(record["pick"], "split")
            self.assertIn("grid", record["repeats"])
            self.assertEqual(plus.select(["grid"], ["grid"], Path(d))["pick"], "clean")
            self.assertEqual(
                plus.select(["tides"], ["ripple"], Path(d))["pick"], "clean"
            )

    def test_map_and_panels(self):
        with self.assertRaises(ValueError):
            fx.page("route", 60, 30, 1280, 720, points=[(-1, 0), (0.6, 0.4)])
        page = fx.page(
            "route", 60, 30, 1280, 720, points=[(0.1, 0.3), (0.55, 0.4), (0.8, 0.2)]
        )
        self.assertIn("stroke-dashoffset", page)
        self.assertNotIn("https:", page)
        self.assertEqual(fx.page("album", 60, 30, 1280, 720).count("<i "), 3)
        for key in ("tides", "ember"):
            self.assertIn("opacity", fx.page(key, 21, 30, 1280, 720))

    def test_guard(self):
        a = np.zeros((60, 90, 3), np.uint8)
        b = np.full_like(a, 170)
        mask = np.zeros(a.shape[:2], np.uint8)
        mask[20:40, 25:65] = 255
        result = plus.guard(a, b, mask)
        self.assertEqual(result[30, 40, 0], 0)
        self.assertEqual(result[0, 0, 0], 170)

    def test_temporary_occlusion(self):
        person = np.full((5, 5), 255, np.uint8)
        black = np.zeros_like(person)
        masks = list(plus.protected_masks([person, black, person, black, black, black]))
        self.assertEqual(len(masks), 6)
        self.assertTrue(masks[1].all())
        self.assertFalse(masks[5].any())

    def test_map_fade(self):
        base = np.zeros((12, 20, 3), np.uint8)
        chart = np.full_like(base, 240)
        self.assertFalse(plus.map_base(base, chart, 0, 81, 1).any())
        center = plus.map_base(base, chart, 40, 81, 1)
        self.assertFalse(center[0].any())
        self.assertGreater(center[4, 4, 0], 100)

    def test_timeline_history(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "proof.json"
            path.write_text(
                '[{"effect":"grid","start":60},{"effect":"zoom","start":20},{"effect":"grid","start":5}]'
            )
            self.assertEqual(plus.history(path, fx.CUTS), ["grid", "zoom", "grid"])
            path.write_text('[{"effect":"missing","start":1}]')
            with self.assertRaises(ValueError):
                plus.history(path, fx.CUTS)

    def test_fade(self):
        seq = np.broadcast_to(
            np.arange(20, dtype=np.uint8)[:, None, None, None] * 7, (20, 12, 12, 3)
        )
        self.assertEqual(plus.analyze(seq, 30)["kind"], "gradual")

    def test_no_learning_from_one_project(self):
        with tempfile.TemporaryDirectory() as d:
            run = Run(Path(d), "brief")
            run.start("test", "plan")
            run.vote("transition", "flash", "grid")
            self.assertEqual(
                plus.select(["grid", "flash"], [], Path(d))["pick"], "grid"
            )

    def test_invalid_reference(self):
        with self.assertRaises(ValueError):
            fx.page(
                "grid",
                21,
                30,
                1280,
                720,
                study={"kind": "mixed", "cells": list(range(9))},
            )
        with self.assertRaises(ValueError):
            fx.page(
                "tides",
                21,
                30,
                1280,
                720,
                study={"kind": "grid", "cells": list(range(9))},
            )

    def test_procedural_endpoints(self):
        a = np.full((64, 64, 3), 42, np.uint8)
        b = 255 - a
        for mode in plus.SHADERS:
            for tick, expected in [(0, a), (255, b)]:
                rgba = np.full((64, 64, 4), tick, np.uint8)

                def signal(raw):
                    return np.full((64, 64), raw[0], np.uint8)

                np.testing.assert_array_equal(
                    plus.shader(mode, a, b, rgba, signal), expected
                )


class Inset(unittest.TestCase):
    def test_crop_uses_display_coordinates(self):
        pixels = np.zeros((90, 180, 3), np.uint8)
        pixels[10:70, 30:150] = 180
        self.assertTrue(np.all(plus.region_frame(pixels, [30, 10, 120, 60]) == 180))
        for box in [[-1, 0, 20, 30], [0, 0, 2, 10], [61, 0, 120, 80], [0, 75, 36, 18]]:
            self.assertRaises(ValueError, plus.region_frame, pixels, box)
