import argparse
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

import scout


class Samples(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.lib = Path(self.temp.name)
        self.url = "https://youtube.com/watch?v=abc12345678&t=26&token=secret"

    def args(self, *flags):
        p = argparse.ArgumentParser()
        scout.configure(p.add_subparsers())
        return p.parse_args(["scout", self.url, *flags])

    def fixture(self, cmd, **kwargs):
        self.assertIn("https://youtu.be/abc12345678", cmd)
        self.assertNotIn("secret", " ".join(cmd))
        self.assertIn("*22.000000-30.000000", cmd)
        for option in [
            "--no-playlist",
            "--ignore-config",
            "--no-plugin-dirs",
            "--no-remote-components",
        ]:
            self.assertIn(option, cmd)
        for fmt in cmd[cmd.index("-f") + 1].split("/"):
            self.assertIn("acodec=none", fmt)
            self.assertTrue(
                "[height<720][width<1280]" in fmt or "[width<720][height<1280]" in fmt
            )
        with av.open(str(Path(kwargs["cwd"]) / "sample.mp4"), "w") as c:
            stream = c.add_stream("mpeg4", rate=24)
            stream.codec_context.width, stream.codec_context.height = 160, 90
            for i in range(192):
                frame = av.VideoFrame.from_ndarray(
                    np.full((90, 160, 3), int(i >= 96) * 200, dtype="uint8"),
                    format="rgb24",
                )
                c.mux(stream.encode(frame))
            c.mux(stream.encode())
        return subprocess.CompletedProcess(cmd, 0)

    def test_cue_and_cache(self):
        with (
            patch("shutil.which", return_value="/bin/tool"),
            patch("subprocess.run", side_effect=self.fixture) as run,
        ):
            scout.run(self.args(), self.lib)
            run.assert_not_called()
            a = scout.run(self.args("--sample"), self.lib)
            b = scout.run(self.args("--sample"), self.lib)
            run.assert_called_once()
        self.assertEqual(a["local"]["at"], 4)
        self.assertEqual(a["local"]["event"]["kind"], "cut")
        self.assertTrue(Path(a["sample"]["path"]).is_file())
        self.assertTrue(b["sample"]["cached"])

    def test_failure(self):
        with (
            patch("shutil.which", return_value="/bin/tool"),
            patch("subprocess.run", side_effect=subprocess.TimeoutExpired("tool", 1)),
        ):
            self.assertRaises(ValueError, scout.run, self.args("--sample"), self.lib)
        self.assertFalse(list(self.lib.rglob("*.mp4")))

    def test_conflict(self):
        with self.assertRaises(ValueError):
            scout.run(self.args("--sample", "--video", "local.mp4"), self.lib)

    def test_limit_in_both_orientations(self):
        from unittest.mock import MagicMock

        from sample_video import validate

        path = self.lib / "frame.mp4"
        path.write_bytes(b"fixture")
        with patch("sample_video.av.open") as reader:
            streams = reader.return_value.__enter__.return_value.streams
            streams.__len__.return_value = 1
            stream = MagicMock(duration=240, time_base=1 / 30)
            streams.video = [stream]
            for w, h in [(854, 480), (472, 840), (768, 576)]:
                stream.codec_context.width, stream.codec_context.height = w, h
                validate(path, 4)
            for w, h in [(720, 1280), (1280, 720), (720, 720), (1920, 480)]:
                stream.codec_context.width, stream.codec_context.height = w, h
                self.assertRaises(ValueError, validate, path, 4)
            streams.__len__.return_value = 2
            stream.codec_context.width, stream.codec_context.height = 854, 480
            self.assertRaises(ValueError, validate, path, 4)
