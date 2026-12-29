"""Local synthetic media shared with the efficiency benchmark."""
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest

import av
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/cinematic-travel-director/scripts"))


def make_clip(path, kind):
    """Four seconds at 24 fps. Frame indices are zero-based."""
    assert kind in {"static", "gesture", "motion", "audio", "flashes", "moving_gesture"}
    with av.open(str(path), "w") as out:
        video = out.add_stream("libx264", rate=24)
        video.codec_context.width, video.codec_context.height = 320, 180
        video.codec_context.pix_fmt = "yuv420p"
        if kind == "audio":
            audio = out.add_stream("aac", rate=48000)
            audio.codec_context.layout = "mono"
        for i in range(96):
            pixels = np.full((180, 320, 3), 55, dtype=np.uint8)
            if kind in ("motion", "moving_gesture"):
                pixels[60:120, i*3:i*3+32] = 230
            if kind in ("gesture", "moving_gesture") and i in (37, 38):
                pixels[80:96, 150:166] = 230
            if kind == "flashes" and i % 2:
                pixels[:] = 210
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = i
            out.mux(video.encode(frame))
            if kind == "audio":
                signal = np.zeros((1, 2000), dtype=np.float32)
                if i == 54:
                    signal[0, :480] = 0.8 * np.sin(np.arange(480) * np.pi / 12)
                chunk = av.AudioFrame.from_ndarray(signal, format="fltp", layout="mono")
                chunk.pts, chunk.sample_rate, chunk.time_base = i*2000, 48000, Fraction(1, 48000)
                out.mux(audio.encode(chunk))
        out.mux(video.encode())
        if kind == "audio":
            out.mux(audio.encode())


class SamplingTests(unittest.TestCase):
    def scan(self, kind):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "samples"
        self.dest.mkdir()
        path = self.dest.parent / "clip.mp4"
        make_clip(path, kind)
        original = path.read_bytes()
        from adaptive import analyze
        result = analyze(path, self.dest)
        self.assertEqual(path.read_bytes(), original)
        json.dumps(result, allow_nan=False)
        self.assertEqual((result["frames"], result["fps"], result["duration"]), (96, 24, 4))
        self.assertEqual({s["file"] for s in result["samples"]}, {p.name for p in self.dest.iterdir()})
        return result

    def test_static_is_sparse(self):
        data = self.scan("static")
        self.assertIn(len(data["samples"]), range(1, 4))
        self.assertEqual(data["audio_tracks"], 0)
        self.assertEqual(data["audio_peaks"], [])

    def test_gesture_pixels_survive(self):
        data = self.scan("gesture")
        event = next(s for s in data["samples"] if s["frame"] in (37, 38))
        self.assertAlmostEqual(event["seconds"], event["frame"] / 24, places=5)
        with Image.open(self.dest / event["file"]) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertGreater(image.convert("L").getpixel((image.width//2, image.height//2)), 180)

    def test_gesture_during_motion(self):
        data = self.scan("moving_gesture")
        self.assertTrue(any(s["frame"] in (37, 38) for s in data["samples"]))

    def test_no_overwrite(self):
        from adaptive import analyze
        self.scan("static")
        with self.assertRaises(FileExistsError):
            analyze(self.dest.parent / "clip.mp4", self.dest)


    def test_motion_includes_middle(self):
        samples = self.scan("motion")["samples"]
        self.assertTrue(any(36 <= s["frame"] <= 60 for s in samples))
        self.assertLess(len(samples), 24)

    def test_audio_transient(self):
        data = self.scan("audio")
        self.assertEqual(data["audio_tracks"], 1)
        self.assertTrue(any(abs(t - 2.25) < 0.03 for t in data["audio_peaks"]))

    def test_overflow_is_visible(self):
        data = self.scan("flashes")
        self.assertLess(len(data["samples"]), 96)
        self.assertIn("overflow", " ".join(data["warnings"]).lower())


if __name__ == "__main__":
    unittest.main()
