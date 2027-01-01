import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts")
)
import camera_inventory as ci
import pipeline


class CameraTests(unittest.TestCase):
    def test_pocket(self):
        for gamma, profile in [("D-Log", "pocket-dlog"), ("Rec.709", "pocket-sdr")]:
            self.assertEqual(pipeline.classify((1, 1, 1), pocket=gamma), profile)
            pipeline.verify_encoding(profile, "hevc", "yuv420p10le", 1)
        for tags in [(9, 18, 9), (2, 2, 2)]:
            with self.assertRaises(ValueError):
                pipeline.classify(tags, pocket="D-Log")
        with self.assertRaises(ValueError):
            pipeline.classify((1, 1, 1), pocket="D-Log", iphone=True)

    def test_identity(self):
        row = ci.identity([("SONY", "ILCE-7CM2", "123"), ("Sony", "ILCE-7CM2", "123")])
        self.assertEqual(row["brand"], "Sony")
        self.assertNotIn("123", str(row))
        self.assertNotEqual(
            row["device"], ci.identity([("Sony", "ILCE-7CM2", "456")])["device"]
        )
        self.assertIsNone(ci.identity([("Apple", "iPhone 17 Pro", "")])["device"])

    def test_conflict(self):
        for a in [("Canon", "R5", ""), ("Sony", "B", ""), ("Sony", "A", "2")]:
            self.assertTrue(ci.identity([("Sony", "A", "1"), a])["conflict"])

    def test_no_profile_from_brand(self):
        for name in ["Canon", "Fujifilm", "Panasonic", "GoPro", "Blackmagic Design"]:
            self.assertEqual(ci.identity([(name, "", "")])["brand"], name)
        self.assertIsNone(ci.identity([("", "", "")])["brand"])

    def test_proxy(self):
        a = np.random.default_rng(3).normal(125, 35, (4, 18, 32))
        self.assertTrue(ci.similar(a, a + 4))
        self.assertFalse(ci.similar(a, a[::-1]))
        self.assertFalse(ci.similar(a * 0, a * 0))
        self.assertFalse(ci.similar(a, a[:3]))

    def test_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "a.MP4"
            p.write_bytes(b"a")
            with patch.object(
                ci, "inspect_file", return_value={"profile": None}
            ) as detect:

                def scan():
                    return ci.scan(
                        [{"id": "one", "path": str(p)}, {"id": "two", "path": str(p)}],
                        root / "cache",
                        {},
                    )

                self.assertEqual(len(scan()["shots"]), 2)
                scan()
                self.assertEqual(detect.call_count, 1)
                side = p.with_name("aM01.XML")
                side.write_text("A")
                scan()
                side.write_text("B")
                scan()
                self.assertEqual(detect.call_count, 3)
                p.write_bytes(b"b")
                scan()
                self.assertEqual(detect.call_count, 4)

    def test_paths(self):
        self.assertEqual(
            ci.local_path("D:\\DCIM\\clip.mov", {"D:\\DCIM": "/mnt/card"}),
            Path("/mnt/card/clip.mov"),
        )
        with self.assertRaises(ValueError):
            ci.local_path("D:\\DCIM\\..\\other", {"D:\\DCIM": "/mnt/card"})

    def test_html(self):
        h = ci.dashboard({"shots": [{"id": "<img>", "path": "<&>"}]})
        self.assertNotIn("<img>", h)
        self.assertIn("&lt;img&gt;", h)

    def test_attached_preview(self):
        from types import SimpleNamespace

        import av

        main = SimpleNamespace(disposition=av.stream.Disposition.default)
        cover = SimpleNamespace(disposition=av.stream.Disposition.attached_pic)
        self.assertIs(pipeline.video_track([main, cover]), main)
        with self.assertRaises(ValueError):
            pipeline.video_track([main, main])
        with self.assertRaises(ValueError):
            pipeline.video_track([cover])

    def test_ambiguous(self):
        a = np.random.default_rng(1).normal(125, 35, (4, 18, 32)).tolist()
        fp = {"duration": 4, "frames": a}
        self.assertEqual(ci.recovery(fp, {"a": fp, "b": fp})["state"], "ambiguous")
        self.assertEqual(
            ci.recovery(fp, {"a": dict(fp, duration=5)})["state"], "unmatched"
        )

    def test_proxy_link_preserves_hold(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a, b = root / "a", root / "b"
            for p in (a, b):
                p.write_bytes(b"a")
            fp = {
                "duration": 4,
                "frames": np.random.default_rng(1)
                .normal(125, 35, (4, 18, 32))
                .tolist(),
            }
            info = {"profile": "iphone-sdr", "brand": "Apple", "live_template": True}
            with (
                patch.object(ci, "inspect_file", return_value=info),
                patch.object(ci, "fingerprint", return_value=fp),
            ):
                row = ci.scan(
                    [{"path": str(a), "proxy": True, "candidates": [str(b)]}],
                    root / "cache",
                    {},
                )["shots"][0]
                self.assertFalse(row["live_template"])
                self.assertIsNone(row["profile"])
                self.assertEqual(row["original_evidence"]["profile"], "iphone-sdr")

    def test_exiftool(self):
        with patch.object(ci.subprocess, "run") as run:
            run.return_value.stdout = (
                b'[{"Make":"Canon","Model":"R5","SerialNumber":"secret","Gamma":"log"}]'
            )
            row, extra = ci.external("exiftool", "tool", Path("a.mov"))
            self.assertEqual(row, ("Canon", "R5", "secret"))
            self.assertEqual(extra, {"Gamma": "log"})
            self.assertNotIn("secret", str(ci.identity([row])))
