import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    import av
except ImportError:
    av = None
if av:
    import reference as ref
    import scout


@unittest.skipUnless(av, "analysis dependencies")
class Scout(unittest.TestCase):
    def test_cues(self):
        url = "https://www.youtube.com/watch?v=abc12345678&t=26s&token=private"
        self.assertEqual(
            scout.parse(url), ("youtube", "https://youtu.be/abc12345678", 26)
        )
        self.assertEqual(scout.parse("https://youtu.be/abc12345678#t=1m2s")[2], 62)
        self.assertEqual(
            scout.parse("https://youtube.com/shorts/abc12345678?start=4")[2], 4
        )
        self.assertEqual(
            scout.parse("https://instagram.com/reel/xyz/?igsh=hidden")[1],
            "https://www.instagram.com/reel/xyz/",
        )
        self.assertEqual(
            scout.parse("https://www.tiktok.com/@a/video/1234567890123456789?t=share")[
                2
            ],
            None,
        )
        for bad in (
            "https://youtube.com.evil/watch?v=abc12345678",
            "https://instagram.com/settings",
            "https://youtu.be/abc12345678?t=-5",
        ):
            with self.assertRaises(ValueError):
                scout.parse(bad)

    def test_levels(self):
        with TemporaryDirectory() as root:
            lib = Path(root)
            url = "https://youtu.be/abc12345678?t=26"
            with patch.object(scout, "probe", return_value="Split example") as call:
                a = scout.record(lib, url)
                call.assert_not_called()
                self.assertEqual(a["evidence"], "link")
                b = scout.record(lib, url, online=True)
                self.assertEqual(b["evidence"], "metadata")
                self.assertEqual(a["id"], b["id"])
                c = scout.record(lib, url, observed="Two moving frames")
                self.assertEqual(c["evidence"], "reported playback")
                self.assertNotEqual(c["id"], scout.record(lib, url + "0")["id"])
                self.assertEqual(ref.summary(ref.read(lib, c["id"])), c)
                with self.assertRaises(ValueError):
                    ref.nearest(ref.read(lib, c["id"]), 26)

    def test_selection(self):
        def clip(i, m):
            return {
                "id": str(i),
                "name": str(i),
                "shape": "wide",
                "duration": 2,
                "events": [],
                "samples": [[10, 1, m] + [20, 60, 50] * 9],
            }

        group = [clip(i, i) for i in range(6)]
        stable = scout.rank(group, "split")
        fast = scout.rank(group, "blur")
        self.assertEqual(stable[0]["out"]["name"], "0")
        self.assertEqual(fast[0]["out"]["name"], "5")
        self.assertEqual(len({s["name"] for p in stable for s in p.values()}), 6)

    def test_local_excerpt(self):
        data = {
            "duration": 4,
            "role": "reference",
            "id": "abc",
            "events": [
                {"kind": "cut", "start": 50, "end": 51, "seconds": 2, "until": 2.04}
            ],
        }
        self.assertEqual(scout.local_event(data, 26, 24)["event"]["start"], 50)
        self.assertIsNone(scout.local_event(data, 24, 24)["event"])
        with self.assertRaises(ValueError):
            scout.local_event(data, 26, 0)
