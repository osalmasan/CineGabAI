import unittest

import numpy as np

import visual_learning as visual


class Layers(unittest.TestCase):
    def test_simultaneous_and_missing(self):
        for count in [6, 9]:
            a = np.zeros((40, 108, 192, 3), dtype="uint8")
            for j, k in enumerate([8, 3, 0, 5, 7, 1, 4, 2, 6][:count]):
                y, x = divmod(k, 3)
                a[5 + 2 * (j // 2) :, y * 36 : y * 36 + 36, x * 64 : x * 64 + 64] = 130
            events = visual.detect(a, np.arange(len(a)) / 30)
            self.assertEqual(len(events), 1)
            e = events[0]
            self.assertEqual(e["kind"], "grid" if count == 9 else "partial-grid")
            self.assertEqual(e["cells"].count(None), 9 - count)
            self.assertEqual(e["cells"][8], 0)
            if count == 6:
                self.assertNotIn(e["kind"], visual.KINDS)

    def test_layered(self):
        a = np.full((20, 108, 192, 3), 40, dtype="uint8")
        a[10:, 36:] = 60
        self.assertEqual(
            [e["start"] for e in visual.detect(a, np.arange(20) / 30)], [10]
        )
        a[:] = 40
        a[10:, :, :64] = 160
        self.assertFalse(visual.detect(a, np.arange(20) / 30))


class Tracking(unittest.TestCase):
    def test_trajectory(self):
        from visual_tracks import continuity, track

        def move(xs, kind):
            return track([[[x, 0.4, x + 0.1, 0.5]] for x in xs], kind)

        a = move([0.2, 0.25, 0.3, 0.35, 0.4], "hand")
        b = move([0.3, 0.35, 0.4, 0.45, 0.5], "hand")
        c = move([0.5, 0.45, 0.4, 0.35, 0.3], "hand")
        self.assertIn("gesture in progress", continuity(a, None)[1])
        self.assertLess(continuity(a, b)[0], continuity(a, c)[0])
        end = move([0.15, 0.24, 0.3, 0.3, 0.3], "hand")
        self.assertLess(continuity(end, None)[0], continuity(a, None)[0])
        self.assertIn(
            "subject reversal",
            continuity(
                move([0.2, 0.25, 0.3, 0.35, 0.4], "face"),
                move([0.5, 0.45, 0.4, 0.35, 0.3], "face"),
            )[1],
        )
        self.assertIsNone(track([[], [], [[0, 0, 0.1, 0.1]], [], []], "face"))

    def test_motion_and_settle(self):
        from visual_tracks import action, continuity, track

        frames = np.zeros((5, 108, 192, 3), dtype="uint8")
        for i, f in enumerate(frames):
            f[36:65, 40 + 8 * i : 72 + 8 * i] = 140
        self.assertGreater(action(frames)["velocity"][0], 0)
        self.assertIsNone(action(np.zeros_like(frames)))
        hand = track(
            [[[x, 0, x + 0.1, 0.1]] for x in [0.1, 0.2, 0.3, 0.4, 0.4]], "hand"
        )
        self.assertIn("gesture settles after cut", continuity(hand, None)[1])

    def test_unknown_tracking(self):
        from visual_tracks import track

        self.assertIsNone(track([[[0.2, 0, 0.3, 0.1], [0.2, 0, 0.3, 0.1]]] * 5, "hand"))
