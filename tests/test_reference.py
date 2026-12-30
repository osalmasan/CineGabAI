import tempfile
import unittest
from pathlib import Path

try:
    import av
    import numpy as np
except ImportError:
    av = None
if av:
    import reference as ref


@unittest.skipUnless(av, "optional analysis dependencies")
class ReferenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lib = self.root / "library"

    def clip(self, name, values):
        path = self.root / (name + ".mp4")
        with av.open(str(path), "w") as out:
            stream = out.add_stream("mpeg4", rate=25)
            stream.cctx.width, stream.cctx.height = 96, 54
            for value in values:
                a = np.broadcast_to(value, (3, 3)).repeat(18, 0).repeat(32, 1)
                frame = av.VideoFrame.from_ndarray(
                    np.repeat(a[:, :, None], 3, 2).astype("uint8"), "rgb24"
                )
                out.mux(stream.encode(frame))
            out.mux(stream.encode())
        return path

    def test_stagger_and_cut(self):
        sequence = (
            [25] * 20
            + [np.where(np.arange(9).reshape(3, 3) <= i, 200, 25) for i in range(9)]
            + [200] * 20
            + [50] * 20
        )
        data = ref.index(self.lib, self.clip("tiles", sequence))
        grid, cut = data["events"]
        self.assertEqual((grid["kind"], grid["start"], grid["end"]), ("grid", 20, 29))
        self.assertEqual(grid["order"], list(range(1, 10)))
        self.assertEqual((cut["kind"], cut["start"], cut["seconds"]), ("cut", 49, 1.96))
        self.assertEqual(ref.read(self.lib, data["id"]), data)
        with self.assertRaises(ValueError):
            ref.read(self.lib, "../outside")

    def test_link_only(self):
        self.assertEqual(
            ref.link("https://www.youtube.com/watch?v=abc12345678&token=secret"),
            "https://youtu.be/abc12345678",
        )
        self.assertEqual(
            ref.link("https://www.instagram.com/reel/abc/?igsh=a"),
            "https://www.instagram.com/reel/abc/",
        )
        self.assertEqual(
            ref.link("https://vm.tiktok.com/abc/?t=a"), "https://vm.tiktok.com/abc/"
        )
        for bad in (
            "file:///etc/passwd",
            "https://evil.tiktok.com.example/video",
            "https://user@youtu.be/a",
        ):
            with self.assertRaises(ValueError):
                ref.link(bad)

    def test_pair_and_dedup(self):
        refclip = self.clip("cut", [25] * 30 + [200] * 30)
        target = ref.index(self.lib, refclip)
        a, b, c = [self.clip(str(v), [v] * 50) for v in (25, 200, 100)]
        copy = self.root / "duplicate.mp4"
        copy.write_bytes(a.read_bytes())
        matches = ref.match(target, 1.2, [b, c, copy, a, refclip], self.lib, 10)
        self.assertEqual(len(matches), 6)
        self.assertEqual(matches[0]["out"]["id"], ref.index(self.lib, a)["id"])
        self.assertEqual(matches[0]["in"]["id"], ref.index(self.lib, b)["id"])
        with self.assertRaises(ValueError):
            ref.match(target, 99, [a, b], self.lib, 1)

    def test_flash(self):
        data = ref.index(self.lib, self.clip("flash", [40] * 20 + [255] + [40] * 20))
        self.assertEqual([e["kind"] for e in data["events"]], ["flash"])

    def test_bookmark_and_local_library(self):
        import argparse

        def run(action, **kwargs):
            return ref.run(
                argparse.Namespace(action=action, library=self.lib, **kwargs)
            )

        url = "https://youtu.be/abc12345678?t=3"
        bookmark = run("add", input=url, source=None, note="arrival")
        with self.assertRaises(ValueError):
            run("show", id=bookmark["id"], at=3)
        path = self.clip("arrival", [40] * 20 + [150] * 20)
        item = run("add", input=str(path), source=url, note="tile")
        self.assertEqual(run("list", find="TILE"), [item])
        self.assertEqual(run("show", id=item["id"], at=0.8)["event"]["start"], 20)
        self.assertEqual(item["shape"], "wide")
        self.assertNotIn("?t", str(item))
        self.assertNotIn(str(self.root), str(ref.read(self.lib, item["id"])))
        self.assertEqual(len(list(self.lib.glob("*.json"))), 2)
        with self.assertRaises(ValueError):
            ref.run(
                argparse.Namespace(
                    action="list", library=Path(ref.__file__).parent, find=""
                )
            )

    def test_vfr_and_visual_check(self):
        from fractions import Fraction

        from PIL import Image

        path = self.root / "vfr.mp4"
        with av.open(str(path), "w") as out:
            stream = out.add_stream("mpeg4", rate=25)
            stream.cctx.width, stream.cctx.height = 96, 54
            for i in range(30):
                frame = av.VideoFrame.from_ndarray(
                    np.full((54, 96, 3), 20 if i < 15 else 225, "uint8"), "rgb24"
                )
                frame.pts = i if i < 15 else i + 5
                frame.time_base = Fraction(1, 25)
                out.mux(stream.encode(frame))
            out.mux(stream.encode())
        data = ref.index(self.lib, path)
        event = ref.nearest(data, 0.8)
        self.assertEqual((event["start"], event["seconds"]), (15, 0.8))
        sheet = ref.strip(self.lib, data, event, path)
        with Image.open(sheet) as image:
            self.assertEqual(image.format, "JPEG")
        with self.assertRaises(ValueError):
            ref.strip(self.lib, data, event, self.clip("wrong", [40] * 30))

    def test_diverse_suggestions(self):
        data = ref.index(self.lib, self.clip("target", [30] * 30 + [180] * 30))
        clips = [self.clip(str(v), [v] * 40) for v in (31, 40, 49, 178, 169, 150)]
        picks = ref.match(data, 1.2, clips, self.lib, 3, shape="wide", diverse=True)
        self.assertEqual(len({p[k]["id"] for p in picks for k in ("out", "in")}), 6)
        with self.assertRaises(ValueError):
            ref.match(data, 1.2, clips, self.lib, 3, shape="vertical")

    def test_scout_local_cue(self):
        import argparse

        path = self.clip("excerpt", [35] * 25 + [160] * 25)
        args = argparse.Namespace(
            action="scout",
            library=self.lib,
            url="https://youtu.be/abc12345678?t=26s",
            at=None,
            probe=False,
            observed=None,
            technique=None,
            video=path,
            offset=25,
            clips=None,
        )
        result = ref.run(args)
        self.assertEqual(result["local"]["event"]["start"], 25)
        self.assertEqual(result["local"]["at"], 1)
        self.assertEqual(result["evidence"], "link")
        self.assertEqual(result, ref.summary(ref.read(self.lib, result["id"])))
