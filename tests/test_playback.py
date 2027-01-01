import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from playback import verify


def movie(path, rate=30, offset=0, extra=0, delay=0, picture_only=False, cut=24):
    with av.open(str(path), "w") as out:
        v = out.add_stream("mpeg4", rate=rate)
        v.cctx.width, v.cctx.height = 96, 54
        if not picture_only:
            a = out.add_stream("aac" if path.suffix == ".mp4" else "pcm_s16le", rate=48000)
            a.cctx.layout = "stereo"
        for i in range(87):
            im = np.full((54, 96, 3), 200 if i >= cut else 20, np.uint8)
            out.mux(v.encode(av.VideoFrame.from_ndarray(im, "rgb24")))
        out.mux(v.encode())
        if not picture_only:
            x = np.zeros((2, 139200 + extra), np.float32)
            for pos in (6000, 72000 + delay, 130000):
                x[:, pos:pos+1200] = .6
            f = av.AudioFrame.from_ndarray(x, format="fltp", layout="stereo")
            f.sample_rate, f.pts, f.time_base = 48000, offset, Fraction(1, 48000)
            out.mux(a.encode(f))
            out.mux(a.encode())


class Playback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ref = Path(tmp.name) / "reference.mov"
        self.out = self.ref.with_name("output.mov")
        movie(self.ref)

    def test_playback(self):
        movie(self.out)
        result = verify(self.out, 30, 87, self.ref)
        self.assertEqual(result["seconds"], 2.9)
        self.assertEqual(result["samples"], 139200)

    def test_aac_transcode(self):
        path = self.out.with_suffix(".mp4")
        movie(path)
        report = verify(path, 30, 87, self.ref)
        self.assertGreater(report["minimum_similarity"], .9)

    def test_collapsed_video_normal_audio(self):
        movie(self.out, rate=2610)
        with av.open(str(self.out)) as c:
            v = c.streams.video[0]
            self.assertEqual(v.frames, 87)
            self.assertEqual(v.duration * v.time_base, Fraction(1, 30))
        with self.assertRaisesRegex(ValueError, "video"):
            verify(self.out, 30, 87, self.ref)

    def test_sync(self):
        for change in (dict(delay=3200), dict(extra=1024), dict(extra=-1600),
                       dict(offset=4800), dict(cut=25), dict(picture_only=True)):
            with self.subTest(change=change):
                movie(self.out, **change)
                with self.assertRaises(ValueError):
                    verify(self.out, 30, 87, self.ref)

    def test_fractional_picture_only(self):
        rate = Fraction(30000, 1001)
        movie(self.out, rate=rate, picture_only=True)
        verify(self.out, rate, 87, self.out, picture_only=True)
        with self.assertRaises(ValueError):
            verify(self.out, 30, 87, self.out, picture_only=True)

    def test_delivery_requires_verified_outputs(self):
        import json
        from unittest.mock import patch
        from travel_agent import Run

        run = Run(self.ref.parent, "film")
        run.start("test", "edit")
        state = json.loads(run.state.read_text())
        state["phase"] = "review"
        run.state.write_text(json.dumps(state))
        run.scan([self.ref])
        with patch("color_pipeline.require_ready"), patch("independent_critic.require_pass", return_value="ok"):
            run.step("review", "checked", "pass")
            with self.assertRaises(ValueError):
                run.step("deliver", "note alone")
            movie(self.out, rate=2610)
            with self.assertRaises(ValueError):
                run.step("deliver", "bad", outputs=[self.out], monitored=True)
            self.assertEqual(run.next()["phase"], "deliver")
            movie(self.out)
            with self.assertRaises(ValueError):
                run.step("deliver", "no playback", outputs=[self.out])
            run.step("deliver", "checked", outputs=[self.out], monitored=True)
        self.assertEqual(run.next()["phase"], "done")
        report = json.loads((run.dir / "playback-0.json").read_text())
        self.assertEqual(report[0]["frames"], 87)
        self.assertEqual(report[0]["file"], str(self.out.resolve()))
