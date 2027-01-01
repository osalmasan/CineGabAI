"""Offline library contracts. No client or running editor required."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import av
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/cinematic-look-director"
sys.path.insert(0, str(SKILL / "scripts"))


class Preview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)

    def cli(self, *args, ok=True):
        p = subprocess.run(
            [sys.executable, SKILL / "scripts/looks.py", *args],
            cwd=self.tmp,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return json.loads(p.stdout) if ok else p.stderr

    def test_preview_signal_and_matte(self):
        src = self.tmp / "day.png"
        pixels = np.full((72, 128, 3), [175, 115, 79], dtype="uint8")
        pixels[:24] = [57, 122, 71]
        Image.fromarray(pixels).save(src)
        mask = self.tmp / "mask.png"
        matte = np.zeros((72, 128), dtype="uint8")
        matte[32:64, 16:56] = 255
        Image.fromarray(matte).save(mask)

        def preview(name, *options):
            return self.cli(
                "preview",
                "tropical",
                src,
                self.tmp / name,
                "--scene",
                "shade",
                "--rec709",
                *options,
            )

        out = preview("base")
        self.assertEqual(out["key"], "tropical")
        self.assertEqual(out["subject"], "off")
        preview("lift", "--matte", mask)
        base = np.asarray(Image.open(self.tmp / "base/graded.png")).astype(float)
        graded = np.asarray(Image.open(self.tmp / "lift/graded.png")).astype(float)
        self.assertGreater(graded[42, 32].mean(), base[42, 32].mean() + 3)
        self.assertEqual(out["finish"], "depth")
        self.assertLess(graded[:, 80:].mean(), base[:, 80:].mean())
        self.assertEqual(preview("old", "--previous")["finish"], "previous")
        preview("old-mask", "--previous", "--matte", mask)
        old = np.asarray(Image.open(self.tmp / "old/graded.png"))
        lifted = np.asarray(Image.open(self.tmp / "old-mask/graded.png"))
        np.testing.assert_array_equal(lifted[:, 80:], old[:, 80:])
        self.assertFalse(np.array_equal(old, base))
        self.assertGreater(abs(base - pixels).mean(), 5)
        preview("zero", "--mix", "0")
        np.testing.assert_array_equal(
            np.asarray(Image.open(self.tmp / "zero/graded.png")), pixels
        )
        for extra in ([], ["--rec709", "--mix", "nan"], ["--rec709", "--mix", "1.1"]):
            self.cli(
                "preview",
                "tropical",
                src,
                self.tmp / "bad",
                "--scene",
                "daylight",
                *extra,
                ok=False,
            )
        self.assertFalse((self.tmp / "bad").exists())
        self.cli(
            "preview",
            "tropical",
            src,
            self.tmp / "base",
            "--scene",
            "shade",
            "--rec709",
            ok=False,
        )

    def test_video_timing_matte_and_hdr(self):
        def clip(name, count, hdr=False):
            path = self.tmp / name
            with av.open(str(path), "w") as out:
                s = out.add_stream("libx264", rate=24)
                s.cctx.width, s.cctx.height = 96, 64
                s.cctx.pix_fmt = "yuv420p"
                s.cctx.color_primaries = s.cctx.colorspace = 1
                s.cctx.color_trc = 16 if hdr else 1
                for i in range(count):
                    rgb = np.full((64, 96, 3), [150 + i, 90, 58], dtype="uint8")
                    out.mux(s.encode(av.VideoFrame.from_ndarray(rgb, format="rgb24")))
                out.mux(s.encode())
            return path

        src = clip("source.mp4", 8)
        dest = self.tmp / "proof"
        args = ["--scene", "daylight", "--rec709", "--input-stage", "v2-skin"]
        for path, extra in [
            (src, ["--matte", clip("short.mp4", 7)]),
            (clip("hdr.mp4", 8, True), []),
        ]:
            self.cli("preview", "tropical", path, dest, *args, *extra, ok=False)
            self.assertFalse(dest.exists())
        result = self.cli("preview", "tropical", src, dest, *args)
        self.assertEqual(result["frames"], 8)
        with av.open(str(dest / "comparison.mp4")) as c:
            self.assertEqual(len(c.streams.audio), 0)
            self.assertEqual(c.streams.video[0].average_rate, 24)
            self.assertEqual(len(list(c.decode(video=0))), 8)

    def test_build_and_trim(self):
        dest = self.tmp / "export"
        self.cli("build", "tropical", dest, "--scene", "daylight")
        self.assertTrue((dest / "04-depth.dctl").is_file())
        self.assertTrue((dest / "03-warm.cube").is_file())
        data = np.loadtxt(dest / "01-base.cube", skiprows=1)
        self.assertEqual(data.shape, (65**3, 3))
        self.assertTrue(((data >= 0) & (data <= 1)).all())
        self.assertGreater(data[1, 0], data[0, 0])
        self.assertTrue((dest / "02-trim.dctl").is_file())
        self.cli("build", "tropical", dest, "--scene", "daylight", ok=False)

    def test_reject_colored_matte(self):
        rgb = self.tmp / "rgb.png"
        Image.new("RGB", (16, 16), (255, 190, 90)).save(rgb)
        self.cli(
            "preview",
            "tropical",
            rgb,
            self.tmp / "bad",
            "--scene",
            "shade",
            "--rec709",
            "--matte",
            rgb,
            ok=False,
        )

    def test_shader_matches_global_trim(self):
        import ctypes as c
        import tropical_v3

        if __package__:
            from .test_looks import compile_shader
        else:
            from test_looks import compile_shader
        recipe = json.loads((SKILL / "learned/tropical/recipe.json").read_text())

        def rgb(y, u, v):
            gray = (int(y) - 16) / 219
            dr = (int(v) - 128) * 1.5748 / 224
            db = (int(u) - 128) * 1.8556 / 224
            return [gray + dr, gray - (0.2126 * dr + 0.0722 * db) / 0.7152, gray + db]

        for scene in recipe["scenes"]:
            tropical_v3.build(self.tmp, recipe, scene)
            shader = compile_shader(
                scene, self.tmp, (self.tmp / "02-trim.dctl").read_text()
            )
            samples = [
                (16, 128, 128),
                (235, 128, 128),
                (90, 105, 93),
                (126, 160, 105),
                (160, 104, 153),
            ]
            raw = np.array([rgb(*s) for s in samples], dtype="f")
            data = raw.copy()
            ptr = data.ctypes.data_as(c.POINTER(c.c_float))
            shader(ptr, len(raw), 0)
            np.testing.assert_array_equal(data, raw)
            shader(ptr, len(raw), 1)
            expected = []
            for y, u, v in samples:
                luma, uv = tropical_v3.trim(
                    np.full((8, 8), y, "uint8"),
                    np.full((4, 4, 2), [u, v], "uint8").transpose(2, 0, 1),
                    recipe,
                    scene,
                )
                expected.append(rgb(luma[0, 0], *uv[:, 0, 0]))
            np.testing.assert_allclose(data, expected, atol=0.007)
