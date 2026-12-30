import unittest

import numpy as np

import qwen_review as qr
import scene_craft as craft


def shot(scale, subject, theme, level):
    return {
        "framing": scale,
        "visible": {subject},
        "groups": {theme},
        "finger": np.full((9, 12), level, dtype=float),
        "cue": "steady",
        "obscured": False,
        "tags": {subject},
        "energy": 1,
    }


class Craft(unittest.TestCase):
    def test_pixels_and_face_area(self):
        frames = np.zeros((5, 54, 96, 3), np.uint8)
        self.assertEqual(craft.framing(frames, 0), "unknown")
        self.assertEqual(craft.framing(frames, 0.14), "closeup")
        self.assertEqual(craft.framing(frames, 0.025), "medium")
        frames[:, 22:32, 43:53] = 255
        self.assertEqual(craft.framing(frames, 0), "detail")
        frames[:] = np.random.default_rng(7).integers(0, 255, frames.shape)
        self.assertEqual(craft.framing(frames, 0), "wide")

    def test_subject_without_scale_and_grounded_action(self):
        self.assertEqual(
            qr.validate('["waterfall","people"]', advanced=True),
            ["waterfall", "person"],
        )
        a = shot("wide", "street", "city", 50)
        self.assertNotIn("cooking", craft.ground(a, {"person", "cooking"}))
        self.assertIn("cooking", craft.ground(a, {"food", "cooking"}))
        self.assertNotIn("walking", craft.ground(a, {"person", "walking"}))

    def test_insert_and_progression(self):
        a = shot("wide", "market", "food", 80)
        b = shot("medium", "cooking", "food", 130)
        c = shot("detail", "dish", "food", 170)
        self.assertGreater(craft.join(a, b), craft.join(a, a))
        self.assertGreater(craft.progress([a, b, c]), craft.progress([c, b, a]))
        self.assertGreater(craft.progress([a, b, c]), craft.progress([a, a, a]))
        self.assertGreater(
            craft.progress([a, b, c]),
            craft.progress([a, shot("wide", "train", "transit", 130), c]),
        )

    def test_independent_composition(self):
        a = shot("wide", "waterfall", "nature", 50)
        b = shot("medium", "waterfall", "nature", 120)
        self.assertGreater(
            craft.join(a, b), craft.join(a, shot("wide", "waterfall", "nature", 120))
        )

    def test_standard_and_experimental_observations_do_not_mix(self):
        with self.assertRaises(ValueError):
            qr.validate('["person"]')
        self.assertEqual(qr.validate('["person","wide"]'), ["person", "wide"])
        self.assertEqual(qr.validate('["person","wide"]', advanced=True), ["person"])

    def test_new_direction_is_opt_in(self):
        import inspect

        import scene_director

        self.assertIs(
            inspect.signature(scene_director.plan).parameters["craft_mode"].default,
            False,
        )
