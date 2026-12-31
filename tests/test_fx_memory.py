import itertools
import unittest

import numpy as np

import fx
import fx_memory as kit


class Memory(unittest.TestCase):
    def test_recipes(self):
        self.assertEqual(len(kit.RECIPES), 9)
        for name in kit.RECIPES:
            self.assertIn(
                "data-composition-id",
                fx.page(name, kit.duration(name, 30), 30, 640, 360),
            )
            self.assertEqual(kit.duration(name, 60), kit.duration(name, 30) * 2)

    def test_no_missing_inputs(self):
        with self.assertRaises(ValueError):
            kit.inputs("mosaic", [], None)
        with self.assertRaises(ValueError):
            kit.inputs("smear", [], True)
        with self.assertRaises(ValueError):
            kit.inputs("triptych", [1], None)
        with self.assertRaises(ValueError):
            kit.check_mask(np.zeros((64, 64), np.uint8))

    def test_frames(self):
        a = np.full((72, 128, 3), 25, np.uint8)
        b = np.full_like(a, 210)
        mask = np.zeros(a.shape[:2], np.uint8)
        mask[:, 40:85] = 255
        for name, (_, n, _) in kit.RECIPES.items():
            pics = [np.full_like(a, 60 + 4 * i) for i in range(n)]
            for value, expect in ((0, a), (255, b)):
                alpha = np.full(mask.shape, value, np.uint8)
                np.testing.assert_array_equal(
                    kit.compose(name, a, b, alpha, pics, mask), expect
                )

    def test_mattes(self):
        a = np.full((72, 128, 3), 25, np.uint8)
        b = np.full_like(a, 210)
        mask = np.zeros(a.shape[:2], np.uint8)
        mask[:, 40:85] = 255
        alpha = np.full_like(mask, 128)
        for name, front, back in [("carry", 25, 210), ("prelap", 210, 25)]:
            out = kit.compose(name, a, b, alpha, [], mask)
            self.assertEqual(out[36, 64, 0], front)
            self.assertEqual(out[36, 10, 0], back)

    def test_native_ranges(self):
        for name in ["burst", "landing"]:
            for n in (11, kit.duration(name, 30), 60):
                runs = kit.ranges(name, n, 11)
                self.assertEqual(
                    [x[0] for x in runs],
                    ["A"] + list(range(1, kit.RECIPES[name][1] + 1)) + ["B"],
                )
                self.assertEqual(runs[0][1], 11)
                self.assertEqual(runs[-1][-1], 11 + n)
                self.assertTrue(all(a[2] == b[1] for a, b in itertools.pairwise(runs)))
        self.assertEqual(
            [b - a for _, a, b in kit.ranges("burst", 52, 0)][1:-1],
            [6, 5, 5, 5, 6, 5, 6, 6, 6],
        )

    def test_active_frames(self):
        a = np.full((72, 128, 3), 25, np.uint8)
        b = np.full_like(a, 210)
        alpha = np.full(a.shape[:2], 128, np.uint8)
        mask = np.zeros_like(alpha)
        mask[:, 40:85] = 255
        for name, (_, count, _) in kit.RECIPES.items():
            with self.subTest(name=name):
                pictures = [np.full_like(a, 60 + i) for i in range(count)]
                out = kit.compose(name, a, b, alpha, pictures, mask, 2)
                self.assertEqual(out.shape, a.shape)
                self.assertFalse(np.array_equal(out, a))
                self.assertFalse(np.array_equal(out, b))
                if name in ("burst", "landing"):
                    self.assertEqual(out[36, 64, 0], 61)

    def test_panel_order_and_mask(self):
        a = np.full((90, 120, 3), 25, np.uint8)
        b = np.full_like(a, 210)
        alpha = np.zeros(a.shape[:2], np.uint8)
        alpha[:, :40] = 179
        pics = [np.full_like(a, 70 + i) for i in range(20)]
        out = kit.compose("triptych", a, b, alpha, pics[:2], None)
        self.assertEqual(out[30, 10, 0], 70)
        self.assertEqual(out[30, 100, 0], 25)
        alpha[:] = 179
        mask = np.zeros_like(alpha)
        mask[:, 40:80] = 255
        wall = kit.compose("mosaic", a, b, alpha, pics, mask)
        self.assertEqual(wall[45, 60, 0], 25)
        self.assertEqual(wall[80, 104, 0], 89)
