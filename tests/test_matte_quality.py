import unittest
from importlib.util import find_spec
from unittest.mock import patch

import matte_quality as mq


@unittest.skipUnless(find_spec("cv2"), "OpenCV required")
class MatteQuality(unittest.TestCase):
    def setUp(self):
        import numpy as np

        self.a = np.zeros((50, 60), np.uint8)
        self.a[10:40, 10:30] = 255
        self.a[10:16, 40:46] = 255
        self.a[23:29, 42:48] = 255
        self.labels = np.full_like(self.a, 128)
        self.labels[10:16, 40:46] = 0
        self.labels[20:24, 27:34] = 255
        self.labels[24:26, 44:46] = 255

    def test_only_confirmed_spill_and_miss_seed_edits(self):
        r = mq.inspect(self.a, self.labels)
        self.assertEqual(r["spill"], 36)
        self.assertEqual(r["lost"], 16)
        self.assertEqual(sorted(r["components"]), ["protected", "protected", "spill"])
        self.assertEqual(len(r["negative"]), 1)
        self.assertEqual(len(r["positive"]), 1)
        s = mq.stroke_value([(12, 20)], r, (0, 0, 60, 50))
        self.assertIn("NegStrokes", s)
        self.assertIn("PosStrokes", s)
        with self.assertRaises(ValueError):
            mq.stroke_value([(1, 2)], r, (10, 10, 20, 20))

    def test_keyframes_skip_lost_or_clean_frames(self):
        clean = self.labels.copy()
        clean[:] = 128
        keys = mq.correction_keys(
            [self.a] * 3,
            [self.labels, self.labels, clean],
            {0: [(11, 15)], 2: [(12, 16)]},
            [(0, 0, 60, 50)] * 3,
        )
        self.assertEqual(list(keys), [0])
        self.assertIn("NegStrokes", keys[0])
        with self.assertRaises(ValueError):
            mq.correction_keys(
                [self.a], [self.labels], {0: [(41, 12)]}, [(0, 0, 60, 50)]
            )

    def test_loss_holds_until_reanchor(self):
        with patch.object(mq, "track", side_effect=[[(13, 13)], ValueError()]):
            p = mq.exclusions([self.a] * 5, {0: (12, 12), 4: (13, 13)}, radius=3)
        self.assertEqual(p, [(12, 12), (13, 13), None, None, (13, 13)])

    def test_occlusion_stops_exclusion_until_reanchor(self):
        labels = self.labels.copy()
        labels[:] = 128
        path = [(15, 20), (28, 22), (15, 20), (15, 20)]
        result = mq.exclusion_labels(
            [labels, self.labels, labels, labels], path, {0, 3}, radius=2
        )
        self.assertEqual([int(x[20, 15]) for x in result], [0, 128, 128, 0])
        self.assertEqual(result[1][22, 28], 255)
        self.assertEqual(labels[20, 15], 128)

    def test_edge_softening_ignores_hard_silhouette(self):
        import numpy as np

        frames = np.stack([self.a] * 3)
        frames[:, 25, 10] = [90, 130, 90]
        frames[1, 26, 10] = 0
        out = mq.stabilize(frames, [self.labels] * 3, [(0, 0)] * 3)
        self.assertEqual(out[1, 25, 10], 110)
        self.assertEqual(out[1, 26, 10], 0)

    def test_preserve_uncertain_and_occluded_detail(self):
        import numpy as np

        clean = self.a.copy()
        clean[10:16, 40:46] = 0
        seq = np.stack([clean, self.a, clean])
        out = mq.stabilize(seq, [self.labels] * 3, [(0, 0)] * 3)
        self.assertEqual(out[1, 12, 42], 0)
        self.assertEqual(out[1, 25, 44], 255)
        self.assertTrue(
            np.array_equal(
                mq.stabilize(seq, [self.labels] * 3, [(0, 0), None, (0, 0)]), seq
            )
        )
        self.assertEqual(out[1, 15, 15], 255)
        self.assertTrue(np.array_equal(seq[1], self.a))


@unittest.skipUnless(find_spec("cv2"), "OpenCV required")
class Selection(unittest.TestCase):
    def test_no_trade_of_quality_for_speed_and_hold_ambiguous(self):
        import numpy as np

        a = np.zeros((40, 60), np.uint8)
        a[10:30, 20:40] = 255
        l = np.full_like(a, 128)
        l[14:24, 26:35] = 255
        l[:8, :] = 0
        b = a.copy()
        b[:5, :5] = 255

        def report(alpha, source="s"):
            from adaptive_mask import verify

            return verify(
                lambda i: (alpha, l),
                list("abc"),
                {},
                source=source,
                method="native",
                tolerance=20,
                inspect_islands=True,
            )

        base = report(a)
        self.assertEqual(
            mq.select_native(base, {"adaptive": report(b), "standard": base})["winner"],
            "standard",
        )
        self.assertIsNone(mq.select_native(base, {"adaptive": report(b)})["winner"])
        self.assertEqual(mq.select_native(base, {"polygon": base})["winner"], "polygon")
        with self.assertRaises(ValueError):
            mq.select_native(base, {"adaptive": report(a, "other")})
        from resolve_edition import Edition

        with Edition(mode="portable", host="studio").active():
            self.assertEqual(
                mq.select_native(base, {"cvt": base, "polygon": base})["winner"],
                "polygon",
            )
        with self.assertRaises(ValueError):
            mq.select_native(
                {**base, "limits": {**base["limits"], "drift": float("nan")}}, {}
            )


class NativeGuard(unittest.TestCase):
    def test_parallel_inputs_required(self):
        from unittest.mock import Mock

        c = Mock()

        def wire(socket, name):
            socket.GetConnectedOutput.return_value.GetTool.return_value.Name = name

        for m in [c.SubjectMask, c.ContourGuard]:
            wire(m.Input, "MaskCanvas")
            m.GetInput.side_effect = {
                "ProcessedFramesLow": 0,
                "ProcessedFramesHigh": 23,
            }.get
        b = c.ProtectedContour
        wire(b.Foreground, "ContourGuard")
        wire(b.Background, "SubjectMask")
        wire(b.EffectMask, "UpperRegion")
        wire(c.ReturnSize.Input, "ProtectedContour")
        b.GetInput.return_value = 1
        mq.check_guard(c, 0, 23)
        from resolve_edition import Edition

        guard = Mock()
        with Edition(host="studio").active():
            mq.bind_guard(c, 0, 23, guard)
            c.ReturnSize.ConnectInput.assert_called_once_with("Input", b.Output)
            self.assertGreaterEqual(guard.call_count, 7)
        with Edition(host="free").active(), self.assertRaises(ValueError):
            mq.bind_guard(c, 0, 23, guard)
        wire(c.SubjectMask.Input, "ContourGuard")
        with self.assertRaises(RuntimeError):
            mq.check_guard(c, 0, 23)
