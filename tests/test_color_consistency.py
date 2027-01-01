import json
import unittest

import av
import numpy as np
import test_color_controller as tc
import test_story_cut

import color_consistency as cc
import color_pipeline as cp
import playback


class Consistency(unittest.TestCase):
    def setUp(self):
        test_story_cut.StoryCut.setUp(self)
        self.story = test_story_cut.plan(self.rows, self.spec)
        self.run = tc.Run(self.home, "p5")
        self.run.dir.mkdir(exist_ok=True)
        self.state = dict(editorial=True, story=self.story, revision=0, phase="finish")
        self.save()
        self.a = np.full((90, 24, 32, 3), 100, "uint8")
        self.rows = [
            dict(
                id=str(i),
                group="a" if i != 1 else "b",
                anchor="0" if i != 1 else "1",
                frames=30,
                skin=False,
            )
            for i in range(3)
        ]

    def save(self):
        self.run.state.write_text(json.dumps(self.state))

    def test_inventory(self):
        with self.assertRaises(ValueError):
            tc.send(self.run, "init", tc.inventory())
        shots = self.story["shots"]
        data = tc.inventory([s["id"] for s in shots])
        for r, s in zip(data["clips"], shots):
            r["frames"] = s["out"] - s["in"]
        tc.send(self.run, "init", data)
        self.state["transition_plan"] = {"id": "changed"}
        self.save()
        with self.assertRaises(ValueError):
            cp.locked(self.run)

    def test_scan(self):
        with self.assertRaises(ValueError):
            cc.reviewed({"sequence": {"sha256": "a"}}, [{"sha256": "b"}])

    def compare(self, x, **kwargs):
        return cc.compare(zip(self.a, x), self.rows, **kwargs)

    def test_return(self):
        x = self.a.copy()
        x[30:60] += 15
        self.assertTrue(self.compare(x)["passed"])
        for shift in [[8, 8, 8], [6, 0, -6]]:
            x[60:] = self.a[60:] + shift
            self.assertFalse(self.compare(x)["passed"])
            self.assertTrue(
                self.compare(
                    x, intent={"2": dict(offset=shift, reason="motivated sunset")}
                )["passed"]
            )

    def test_interior(self):
        x = self.a.copy()
        x[76:] += 10
        self.assertFalse(self.compare(x)["passed"])

    def test_coverage(self):
        x = self.a.copy()
        x[33:35, :, ::2] = 200
        r = self.compare(x)
        self.assertFalse(r["passed"])
        self.assertEqual(r["gaps"], [[33, 35]])
        self.assertEqual(r["compared"], 88)
        with self.assertRaises(ValueError):
            self.compare(x[:-1])

    def test_skin(self):
        self.rows[2]["skin"] = True
        self.a[60:, 4:12, 4:12] = [165, 105, 70]
        self.assertFalse(self.compare(self.a)["passed"])
        info = {
            "2": dict(skin={str(t): [4, 4, 12, 12] for t in range(30)}, validated=True)
        }
        self.assertTrue(self.compare(self.a, intent=info)["passed"])
        x = self.a.copy()
        x[60:, 4:12, 4:12] = [130, 110, 90]
        self.assertFalse(self.compare(x, intent=info)["passed"])

    def test_geometry(self):
        a = np.random.default_rng(2).integers(10, 230, self.a.shape, dtype="uint8")
        plan = {
            "joins": [
                dict(
                    start=22,
                    end=38,
                    selected="zoom_push",
                    keys=[[i, 1.15, 0] for i in range(22, 38)],
                )
            ]
        }
        x = a.copy()
        for i in range(22, 38):
            x[i] = cc.transform(a[i], 1.15, 0)
        self.assertTrue(cc.compare(zip(a, x), self.rows, plan=plan)["passed"])
        x[22:38, :, :, 0] += 16
        self.assertFalse(cc.compare(zip(a, x), self.rows, plan=plan)["passed"])

    def test_export(self):
        paths = []
        for u in [110, 157]:
            path = self.home / f"{u}.mov"
            paths.append(path)
            with av.open(str(path), "w") as out:
                s = out.add_stream("libx264", rate=30)
                s.cctx.width = 192
                s.cctx.height = 108
                s.cctx.pix_fmt = "yuv420p"
                for i in range(10):
                    im = np.full((162, 192), 120, np.uint8)
                    im[108:135] = u
                    out.mux(s.encode(av.VideoFrame.from_ndarray(im, format="yuv420p")))
                out.mux(s.encode())
        with self.assertRaises(ValueError):
            playback.verify(paths[1], 30, 10, paths[0], picture_only=True)
        with self.assertRaises(ValueError):
            cc.encoding(paths[0])

    def test_protect(self):
        x = np.array([[0.67, 0.42, 0.31], [0.5, 0.5, 0.5], [0.1, 0.5, 0.75]])
        y = cc.protect(x, x + [0.06, 0.01, -0.04])
        self.assertLess(abs(y[:2] - x[:2]).max(), 0.02)
        self.assertGreater(y[2, 0] - x[2, 0], 0.04)

    def test_graded_event(self):
        import music_cut

        a = np.random.default_rng(90).integers(60, 170, (54, 96)).astype(float)
        b = a * 1.2 + 9
        self.assertEqual(music_cut.graded_event(a, [(4, b), (5, np.roll(b, 1, 0))]), 4)
        self.assertIsNone(music_cut.graded_event(a, [(4, b), (5, b)]))
        self.assertIsNone(
            music_cut.graded_event(a, [(4, np.ones_like(b)), (5, np.roll(b, 1, 0))])
        )

    def test_cut_review_and_repair(self):
        self.rows[1]["anchor"] = "0"
        self.rows[1]["group"] = "a"
        self.a[30:60] += 60
        q = self.compare(self.a)
        self.assertEqual(q["cuts"][0]["frame"], 30)
        self.assertTrue(q["cuts"][0]["review"])
        self.assertTrue(q["passed"])
        x = self.a.copy()
        x[30:60] += 10
        self.assertEqual(self.compare(x)["recheck"], ["0", "1", "2"])

    def test_files(self):
        paths = []
        for name in ["ref", "result"]:
            path = self.home / (name + ".mov")
            with av.open(str(path), "w") as out:
                s = out.add_stream("libx264", rate=30)
                s.cctx.width = 32
                s.cctx.height = 24
                s.cctx.pix_fmt = "yuv420p"
                s.cctx.color_range = s.cctx.color_primaries = s.cctx.colorspace = (
                    s.cctx.color_trc
                ) = 1
                for a in self.a:
                    out.mux(s.encode(av.VideoFrame.from_ndarray(a, format="rgb24")))
                out.mux(s.encode())
            paths.append(path)
        self.assertTrue(cc.audit(*paths, self.rows, fps=30, look="test")["passed"])
        with self.assertRaises(ValueError):
            cc.audit(*paths, self.rows, fps=25, look="test")

    def test_unsupported(self):
        e = dict(selected="dissolve", start=25, end=35, keys=[])
        q = self.compare(self.a, plan={"joins": [e]})
        self.assertEqual(q["gaps"], [[25, 35]])
        self.assertFalse(q["passed"])

    def test_reference_identity(self):
        state = {"clips": {"x": {"passes": {"post": {"reference_sha256": "approved"}}}}}
        cp.require_reference(state, {"source_hash": "approved"})
        with self.assertRaises(ValueError):
            cp.require_reference(state, {"source_hash": "different"})

    def test_occlusion(self):
        self.rows[2]["skin"] = True
        self.a[60:, 4:12, 4:12] = [165, 105, 70]
        info = {
            "2": dict(
                skin={str(t): [4, 4, 12, 12] for t in range(29)},
                validated=True,
                occluded={"29": "foreground passerby"},
            )
        }
        q = self.compare(self.a, intent=info)
        self.assertEqual(q["occluded"], [89])
        self.assertTrue(q["passed"])
        info["2"]["skin"] = {}
        self.assertFalse(self.compare(self.a, intent=info)["passed"])

    def test_editorial_command(self):
        from types import SimpleNamespace

        shots = self.story["shots"]
        data = tc.inventory([s["id"] for s in shots])
        for row, shot in zip(data["clips"], shots):
            row.update(frames=shot["out"] - shot["in"], skin=False)
        tc.send(self.run, "init", data)
        path = self.home / "grade.mov"
        with av.open(str(path), "w") as out:
            s = out.add_stream("libx264", rate=30)
            s.cctx.width, s.cctx.height, s.cctx.pix_fmt = 32, 24, "yuv420p"
            s.cctx.color_range = s.cctx.color_primaries = s.cctx.colorspace = (
                s.cctx.color_trc
            ) = 1
            for _ in range(self.story["frames"]):
                out.mux(s.encode(av.VideoFrame.from_ndarray(self.a[0], format="rgb24")))
            out.mux(s.encode())
        file = self.home / "compare.json"
        file.write_text(
            json.dumps(dict(proof=str(path), reference=str(path), look="identity"))
        )
        result = cp.command(self.run, SimpleNamespace(operation="compare", file=file))
        self.assertEqual(result["compared"], self.story["frames"])
        self.assertTrue(result["passed"])
