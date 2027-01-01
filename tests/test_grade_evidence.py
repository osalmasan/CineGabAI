import unittest

import numpy as np

import critic_evidence as ce


class GradeEvidenceTest(unittest.TestCase):
    def setUp(self):
        level = np.tile(np.arange(40, 200), (96, 1))
        self.source = (level[..., None] + [14, 0, -6]).astype(np.uint8)
        self.box = [50, 18, 110, 78]

    def test_local_vs_shared(self):
        a = self.source
        b = a.copy()
        b[18:78, 50:110] = a[18:78, 50:110] - [3, 0, -1]
        result = ce.grade_evidence.cheeks(a, b, self.box)
        self.assertEqual(result["kind"], "local_chroma_loss")
        self.assertEqual(len(result["sides"]), 2)
        for other in (a, a + [6, 0, -6], a * 0.8, a[:, ::-1]):
            self.assertNotEqual(
                ce.grade_evidence.cheeks(a, other, self.box)["kind"],
                "local_chroma_loss",
            )

    def test_dark_cheeks(self):
        x = np.zeros_like(self.source)
        self.assertEqual(
            ce.grade_evidence.cheeks(x, x, self.box)["kind"], "unavailable"
        )

    def trace(self, offsets, cuts=()):
        a = self.source
        return ce.source_report(
            ((a, (a.astype(float) + x).astype(np.uint8)) for x in offsets),
            30,
            cuts=cuts,
        )["changes"]

    def test_drift_and_step_both_directions(self):
        for sign in (1, -1):
            ramp = [sign * np.array([i // 6, 0, -i // 6]) for i in range(36)]
            events = self.trace(ramp)
            self.assertEqual([e["kind"] for e in events], ["balance_drift"])
            self.assertGreater(events[0]["red_minus_blue"] * sign, 0)
            events = self.trace([0] * 18 + [sign * 4] * 18)
            self.assertEqual(
                [(e["kind"], e["start"]) for e in events], [("exposure_step", 18)]
            )
            self.assertGreater(events[0]["level_change"] * sign, 0)

    def test_stable_looks_cuts_and_flashes(self):
        self.assertFalse(self.trace([0] * 18 + [6] * 18, [18]))
        self.assertFalse(self.trace([0] * 15 + [8] * 3 + [0] * 18))
        self.assertFalse(self.trace([[10, 2, -8]] * 36))
        self.assertFalse(self.trace([0] * 18 + [[7, 0, -7]] * 18))

    def test_do_not_bridge_skipped_frames_or_follow_source_light(self):
        a = self.source
        b = a + 7
        pairs = [(a, a)] * 18 + [(a, a[:, ::-1])] + [(a, b)] * 18
        self.assertEqual(ce.source_report(pairs, 30)["changes"], [])
        self.assertEqual(
            ce.source_report([(a, a)] * 18 + [(b, b)] * 18, 30)["changes"], []
        )
        self.assertEqual(
            ce.source_report([(a, a)] * 18 + [(a, b)] * 18, 30, [18])["changes"], []
        )

    def test_partial_flash_and_shared_white_balance(self):
        a = self.source
        b = a.copy()
        b[:48, :80] += 15
        self.assertFalse(ce.source_report([(a, a)] * 15 + [(a, b)] * 16, 30)["changes"])
        ramp = [
            (a.astype(float) + [i / 4, 0, -i / 4]).astype(np.uint8) for i in range(42)
        ]
        self.assertFalse(ce.source_report(zip(ramp, ramp), 30)["changes"])

    def test_paired_decode_uses_only_screened_boxes(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        import av

        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.mov"
            proof = Path(tmp) / "proof.mov"
            for path in (source, proof):
                with av.open(str(path), "w") as output:
                    stream = output.add_stream("libx264rgb", rate=30)
                    stream.cctx.width = 160
                    stream.cctx.height = 96
                    stream.cctx.pix_fmt = "rgb24"
                    stream.cctx.options = {"crf": "0"}
                    for i in range(20):
                        image = self.source.copy()
                        if path == proof and i == 8:
                            image[18:78, 50:110] = self.source[18:78, 50:110] - [
                                3,
                                0,
                                -1,
                            ]
                        output.mux(
                            stream.encode(
                                av.VideoFrame.from_ndarray(image, format="rgb24")
                            )
                        )
                    output.mux(stream.encode())
            report = {"file": str(proof), "fps": "30/1", "frames": 20}
            faces = [
                {"frame": i, "box": self.box, "screen": label}
                for i, label in [(7, "object"), (8, "person"), (9, "person")]
            ]
            checks = ce.compare_source(report, source, faces)["cheeks"]
            self.assertEqual(
                [(c["frame"], c["kind"]) for c in checks],
                [(8, "local_chroma_loss"), (9, "measured")],
            )
            faces[1]["cheeks_visible"] = False
            result = ce.compare_source(report, source, faces)
            self.assertEqual([c["frame"] for c in result["cheeks"]], [9])
            self.assertEqual([c["frame"] for c in result["unverified_regions"]], [8])
            self.assertEqual(
                result["unverified_regions"][0]["kind"], "region_chroma_loss"
            )
