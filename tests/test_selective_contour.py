import unittest
from importlib.util import find_spec

import matte_quality as mq


@unittest.skipUnless(find_spec("numpy"), "analysis extras")
class SelectiveContour(unittest.TestCase):
    def test_skip_clean_and_limit_to_approved_patch(self):
        import numpy as np

        ref = np.zeros((3, 40, 60), np.uint8)
        ref[:, 8:30, 15:40] = 255
        raw = ref.copy()
        region = (10, 10, 15, 12)
        self.assertEqual(mq.local_change(ref, raw, raw, region)["outside"], 0)
        repair = raw.copy()
        repair[:, 13, 16] = 128
        self.assertEqual(mq.local_change(ref, raw, repair, region)["outside"], 0)
        repair[:, 29, 22] = 0
        self.assertGreater(mq.local_change(ref, raw, repair, region)["outside"], 0)
        with self.assertRaises(ValueError):
            mq.local_change(ref, raw, repair, (0, 0, 100, 80))

    def test_blur_or_shape_regression_requires_guard(self):
        import numpy as np

        ref = np.zeros((3, 40, 60), np.uint8)
        ref[:, 8:30, 15:40] = 255
        soft = ref.copy()
        soft[:, :, 14:20] = 130
        stats = mq.local_change(ref, ref, soft, (10, 0, 20, 40))
        self.assertFalse(stats["safe"])
        self.assertTrue(mq.local_change(ref, ref, ref, (10, 0, 20, 40))["safe"])

    @unittest.skipUnless(find_spec("cv2"), "component diagnostics")
    def test_lazy_policy_and_guard_fallback(self):
        from unittest.mock import Mock

        import numpy as np

        from adaptive_mask import verify
        from resolve_edition import Edition

        a = np.zeros((3, 40, 60), np.uint8)
        a[:, 8:30, 15:40] = 255
        labels = np.full_like(a[0], 128)
        labels[10:16, 20:30] = 255
        labels[0:8, :] = 0
        b = a.copy()
        b[1, 3:6, 17:22] = 255

        def score(alpha):
            return verify(
                lambda i: (alpha[i], labels),
                [1, 2, 3],
                {},
                source="clip",
                method=str(id(alpha)),
                tolerance=12,
                inspect_islands=True,
            )

        trial = Mock(return_value=a)
        with Edition(host="studio").active():

            def run(raw):
                return mq.contour_policy(a, raw, (10, 0, 40, 30), score, trial)

            self.assertEqual(run(a)["route"], "direct")
            trial.assert_not_called()
            self.assertEqual(run(b)["route"], "local")
            trial.return_value = b
            self.assertEqual(run(b)["route"], "hold")
            trial.return_value = a
            with self.assertRaises(ValueError):
                mq.contour_policy(a, b, (10, 0, 40, 30), score, trial, occluded=[True])
            trial.reset_mock()
            self.assertEqual(
                mq.contour_policy(
                    a, b, (10, 0, 40, 30), score, trial, occluded=[False, True, False]
                )["route"],
                "hold",
            )
            trial.assert_not_called()

    def test_no_live_work_on_portable(self):
        from resolve_edition import Edition

        with Edition(mode="portable", host="studio").active():
            self.assertEqual(
                mq.contour_policy(None, None, None, None, None)["route"], "polygon"
            )


class NativeContour(unittest.TestCase):
    def test_readback_and_invalid_settings(self):
        from unittest.mock import Mock

        from resolve_edition import Edition

        c = Mock()
        m, u = c.LocalContour, c.ContourWindow
        for tool in (m, u):
            settings = {}
            tool.GetInput.side_effect = settings.get

            def put(k, v, s=settings):
                s[k] = v
                return True

            tool.SetInput.side_effect = put
        m.Background.GetConnectedOutput.return_value.GetTool.return_value.Name = (
            "RestoreFrame"
        )
        m.EffectMask.GetConnectedOutput.return_value.GetTool.return_value.Name = (
            "ContourWindow"
        )
        guard = Mock()
        with Edition(host="studio").active():
            args = c, (3840, 2160), (1280, 720), (510, 62, 380, 328)
            mq.bind_local(*args, 3, 0.3, 0.72, 0.004, guard)
            self.assertAlmostEqual(u.GetInput("Center")[2], 1 - 226 / 720)
            self.assertEqual(m.GetInput("MatteBlur"), 3)
            m.SetInput.reset_mock()
            mq.bind_local(*args, 3, 0.3, 0.72, 0.004, guard, verify_only=True)
            m.SetInput.assert_not_called()
            m.GetAttrs.return_value = {"TOOLB_PassThrough": True}
            with self.assertRaises(RuntimeError):
                mq.bind_local(*args, 3, 0.3, 0.72, 0.004, guard, verify_only=True)
            m.GetAttrs.return_value = {}
            with self.assertRaises(ValueError):
                mq.bind_local(*args, 3, 0.8, 0.2, 0.004, guard)
            m.Background.GetConnectedOutput.return_value.GetTool.return_value.Name = (
                "MediaIn1"
            )
            with self.assertRaises(RuntimeError):
                mq.bind_local(*args, 3, 0.3, 0.72, 0.004, guard)
