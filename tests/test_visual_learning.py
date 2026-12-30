import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

import visual_learning as learn


def pattern(order, box=(24, 9, 144, 90), step=3):
    x, y, w, h = box
    a = np.zeros((52, 108, 192, 3), np.uint8) + 35
    for j, k in enumerate(order):
        row, col = divmod(k, 3)
        a[
            8 + step * j :,
            y + row * h // 3 : y + (row + 1) * h // 3,
            x + col * w // 3 : x + (col + 1) * w // 3,
        ] = 200
    return a


def video(path, a):
    with av.open(str(path), "w") as out:
        v = out.add_stream("mpeg4", rate=30)
        v.cctx.width, v.cctx.height = 192, 108
        for rgb in a:
            out.mux(v.encode(av.VideoFrame.from_ndarray(rgb, "rgb24")))
        out.mux(v.encode())
    return path


class Learn(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = self.root / "library"

    def test_geometry_and_order(self):
        for box, step in [
            ((15, 24, 108, 63), 2),
            ((0, 0, 192, 108), 1),
            ((42, 9, 144, 81), 4),
        ]:
            order = [7, 2, 5, 1, 6, 8, 0, 4, 3]
            a = pattern(order, box, step)
            event = learn.detect(a, np.arange(len(a)) / 30)[0]
            self.assertEqual(event["kind"], "grid")
            self.assertEqual(event["cells"], [step * order.index(i) for i in range(9)])
            np.testing.assert_allclose(event["box"], box, atol=2)

    def test_controls(self):
        a = pattern([])
        self.assertEqual(learn.detect(a, np.arange(len(a)) / 30), [])
        a[15] = 245
        self.assertEqual(
            [r["kind"] for r in learn.detect(a, np.arange(len(a)) / 30)], ["flash"]
        )
        a[:] = 40
        a[22:] = 200
        self.assertEqual(
            [r["kind"] for r in learn.detect(a, np.arange(len(a)) / 30)], ["cut"]
        )
        for i, f in enumerate(a):
            f[:] = 20
            f[:, i * 2 : i * 2 + 46] = 170
        self.assertFalse(learn.detect(a, np.arange(len(a)) / 30))

    def test_columns(self):
        a = pattern([])
        for j in range(3):
            a[10 + 6 * j :, 18:90, 32 + 42 * j : 74 + 42 * j] = 180
        self.assertEqual(learn.detect(a, np.arange(len(a)) / 30)[0]["kind"], "columns")

    def test_private_recall(self):
        src = video(self.root / "source.mp4", pattern(range(9)))
        item = learn.learn(self.lib, src)
        with patch.object(learn, "scan", side_effect=AssertionError):
            self.assertEqual(learn.learn(self.lib, src), item)
        src.unlink()
        self.assertEqual(learn.recall(self.lib, item["id"]), item)
        self.assertNotIn(str(self.root), str(item))
        self.assertRaises(ValueError, learn.recall, self.lib, "../test")

    def test_reuse_and_transfer(self):
        src = video(self.root / "source.mp4", pattern(range(9)))
        dark = video(self.root / "dark.mp4", pattern([]))
        light = video(self.root / "light.mp4", pattern([]) + 160)
        item = learn.learn(self.lib, src)
        src.unlink()
        result = learn.apply(self.lib, [item], [light, dark], self.root / "proof")
        self.assertEqual(result["pair"]["out"]["name"], "dark.mp4")
        self.assertEqual(result["proof"]["verified_cells"], 9)
        self.assertTrue((self.root / "proof/clean.mp4").exists())
        self.assertRaises(
            FileExistsError,
            learn.apply,
            self.lib,
            [item],
            [light, dark],
            self.root / "proof",
        )
        self.assertEqual(
            learn.apply(self.lib, [item], [dark, dark])["status"], "no match"
        )
        reverse = video(self.root / "rev.mp4", 235 - pattern(range(9)))
        other = learn.learn(self.lib, reverse)
        self.assertEqual(
            learn.apply(self.lib, [other], [dark, light])["pair"]["out"]["name"],
            "light.mp4",
        )
        self.assertEqual(
            learn.apply(self.lib, [learn.learn(self.lib, dark)], [dark, light])[
                "status"
            ],
            "no pattern",
        )

    def test_cue_requires_authorization(self):
        import argparse

        parser = argparse.ArgumentParser()
        learn.configure(parser.add_subparsers())
        url = "https://youtu.be/abc12345678?t=12"
        with patch("sample_video.capture") as capture:
            self.assertRaises(
                ValueError, learn.run, parser.parse_args(["learn", url]), self.lib
            )
            capture.assert_not_called()
            capture.return_value = (
                video(self.root / "sample.mp4", pattern(range(9))),
                8,
                True,
            )
            result = learn.run(parser.parse_args(["learn", url, "--sample"]), self.lib)
            capture.assert_called_once_with(self.lib, url.split("?")[0], 12.0)
            self.assertEqual(result["sample_offset"], 8)
            self.assertEqual(
                result["patterns"],
                learn.run(parser.parse_args(["learn", "--reuse", "auto"]), self.lib)[
                    "patterns"
                ],
            )

    def test_rows_and_unverified(self):
        a = pattern([])
        for j in range(3):
            a[10 + 6 * j :, 36 * j : 36 * j + 36] = 180
        self.assertEqual(learn.detect(a, np.arange(len(a)) / 30)[0]["kind"], "rows")
        same = video(self.root / "still.mp4", pattern([]))
        self.assertEqual(learn.verify(same, pattern([]), pattern([]), [10] * 9), 0)

    def test_private_folder(self):
        self.lib.mkdir()
        (self.lib / "patterns").symlink_to(self.root, target_is_directory=True)
        self.assertRaises(
            ValueError, learn.learn, self.lib, video(self.root / "src.mp4", pattern([]))
        )

    def test_non_grid(self):
        a = pattern([])
        a[:, :54] = 170
        b = a[:, ::-1].copy()
        for kind in ["dissolve", "dip", "open-x", "open-y"]:
            clip = a.copy()
            clip[23:] = b[23:]
            for i in range(13):
                t = i / 12
                if kind == "dissolve":
                    clip[10 + i] = (1 - t) * a[0] + t * b[0]
                elif kind == "dip":
                    clip[10 + i] = abs(2 * t - 1) * (a[0] if t < 0.5 else b[0])
                else:
                    y, x = np.indices(a.shape[1:3])
                    r = x / 192 if kind == "open-x" else y / 108
                    clip[10 + i] = b[0] * (abs(2 * r - 1) < t)[..., None]
            events = learn.detect(clip, np.arange(len(clip)) / 30)
            self.assertIn(kind, [e["kind"] for e in events])
            item = next(e for e in events if e["kind"] == kind)
            self.assertLessEqual(abs(item["start"] - 11), 1)
            self.assertLessEqual(abs(item["end"] - 23), 2)
        a[10:23] = a[10:23] * np.linspace(1, 0, 13)[:, None, None, None]
        a[23:] = 0
        self.assertFalse(learn.detect(a, np.arange(len(a)) / 30))

    def test_editorial(self):
        from visual_editor import judge

        faces = [(0.23, 0.45, 0.42, 0.65)]
        f = {"focus": [0.4, 0.5], "line": 0.4, "move": [2, 0], "faces": faces}
        self.assertEqual(judge(f, f, "grid")["choice"], "clean")
        g = dict(f, faces=[])
        self.assertEqual(judge(g, g, "grid")["choice"], "effect")
        self.assertGreater(
            judge(g, dict(g, move=[-2, 0], focus=[0.95, 0.5]), "cut")["penalty"],
            judge(g, g, "cut")["penalty"],
        )
        self.assertEqual(judge(g, dict(g, faces=None), "grid")["choice"], "review")
        self.assertEqual(judge(g, g, "dip")["choice"], "review")

    def test_inset_update_is_not_cut(self):
        a = pattern([])
        a[18:, :, :70] = 200
        self.assertFalse(learn.detect(a, np.arange(len(a)) / 30))

    def test_proofs(self):
        a = pattern([])
        b = a.copy() + 130
        for kind in ("cut", "open-x", "open-y", "dip", "dissolve"):
            event = {
                "kind": kind,
                "ticks": [0, 0.1, 0.2],
                "curve": [-0.4, 0, 1] if kind == "dip" else [0.1, 0.6, 1.0],
            }
            x = video(self.root / "x.mp4", a)
            y = video(self.root / "y.mp4", b)
            pair = {
                "out": {"id": "x", "shape": "wide", "seconds": 0.7},
                "in": {"id": "y", "shape": "wide", "seconds": 0.7},
            }
            result = learn.proof(self.root / kind, {"x": x, "y": y}, pair, event)
            self.assertEqual(result["verified_cells"], 9)

    def test_choose_kind_and_fallback(self):
        clip = pattern([])
        clip[22:] = 180
        item = learn.learn(self.lib, video(self.root / "cut.mp4", clip))
        clips = [
            video(self.root / "a.mp4", pattern([])),
            video(self.root / "b.mp4", pattern([]) + 135),
        ]
        with patch(
            "visual_editor.rectangles", side_effect=lambda frames: [None] * len(frames)
        ):
            res = learn.apply(self.lib, [item], clips, kind="cut")
            self.assertEqual(res["event"]["kind"], "cut")
            self.assertEqual(res["editor"]["face_check"], "unavailable")
            self.assertEqual(
                learn.apply(self.lib, [item], clips, kind="dip")["status"], "no pattern"
            )

    def test_handoff_keeps_warnings(self):
        result = {
            "status": "review required",
            "id": "abc",
            "event": {"kind": "dip", "start": 6},
            "editor": {
                "choice": "review",
                "flags": ["confirm chapter break"],
                "face_check": "sampled",
            },
            "pair": {k: {"name": k, "seconds": 1.5, "cost": 5} for k in ("out", "in")},
        }
        brief = learn.handoff(result)
        self.assertEqual(brief["flags"], ["confirm chapter break"])
        self.assertEqual(brief["in"]["seconds"], 1.5)
        self.assertEqual(brief["status"], "review required")
