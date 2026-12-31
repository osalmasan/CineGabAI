import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from density import summarize, hsv_source
from camera_match import compare


class Density(unittest.TestCase):
    def test_hsv(self):
        self.assertIn("1.040000f", hsv_source(1.04))
        for value in (float("nan"), 0, 2):
            with self.assertRaises(ValueError):
                hsv_source(value)

    def test_skin_and_picture_independent(self):
        base = np.full((2,16,16,3), 120, np.uint8)
        base[:,4:12,4:12] = [160,106,85]
        marks = [dict(id="1", frames=2, crop=[0,0,1,1],
                      check=[[i,2,2,1] for i in range(2)],
                      skin=[[i,8,8,1] for i in range(2)])]
        def check(b):
            report = compare(base,b,marks,stage="look",batch=True)
            return summarize(report,marks)[0]
        self.assertIn("no measurable response", check(base)["flags"])
        b = base.copy()
        b[:,4:12,4:12,0] += 25
        row = check(b)
        self.assertGreater(row["chroma90_delta"],0)
        self.assertIn("skin chroma",row["flags"])
        b[:,4:12,4:12] = 120
        self.assertEqual(check(b)["skin"], "unverified")
        marks[0]["skin_hold"] = "face exits"
        self.assertEqual(check(base)["skin"], "unverified")

    def test_three_independent_comparisons(self):
        import json
        import tempfile
        from unittest.mock import patch
        import density
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inputs = [root/name for name in ("marks", "control", "hsv", "mixer", "slice")]
            for i, path in enumerate(inputs):
                path.write_text("[]" if not i else str(i))
            argv = ["density", "compare", *map(str, inputs), str(root/"reports")]
            with patch.object(sys, "argv", argv), patch.object(density, "proof", return_value={}) as proof, \
                    patch.object(density, "summarize", return_value=[{"flags":["clipping"]}]):
                self.assertEqual(density.main(), 1)
                self.assertEqual([c.args[1:3] for c in proof.call_args_list],
                                 [(inputs[1], candidate) for candidate in inputs[2:]])
                self.assertTrue(json.loads((root/"reports/summary.json").read_text())["methods"])
                with self.assertRaises(FileExistsError):
                    density.main()
                inputs[-1].write_bytes(inputs[1].read_bytes())
                with self.assertRaisesRegex(ValueError, "distinct proofs"):
                    density.main()

    def test_new_clipping_cannot_cancel_recovered_pixels(self):
        from density import excursions
        a = np.array([[[1., .5, 0.], [.5, .5, .5]]])
        b = a[:,::-1,:]
        self.assertEqual(excursions(a, b), {"high": [1,0,0], "low": [0,0,1]})
        self.assertEqual(excursions(a, a), {"high": [0,0,0], "low": [0,0,0]})

    def test_video_range_conversion(self):
        import av
        from density import rgb_signal
        yuv = np.full((3,4,4), 2048, dtype=np.uint16)
        yuv[0,0] = 256
        yuv[0,1] = 3760
        yuv[0,2] = 3890
        frame = av.VideoFrame(4, 4, "yuv444p12le")
        for plane, values in zip(frame.planes, yuv):
            np.ndarray((4,4), dtype="<u2", buffer=plane, strides=(plane.line_size,2))[:] = values
        rgb = rgb_signal(frame)
        np.testing.assert_allclose(rgb[0], 0)
        np.testing.assert_allclose(rgb[1], 1)
        self.assertTrue((rgb[2] > 1).all())

    def test_default_native_template_rejects_unverified_grade(self):
        import tempfile
        import density
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "native-hsv-03ad746e.drx"
            path.write_bytes(b"unknown")
            with self.assertRaises(ValueError):
                density.native_template(Path(folder))
