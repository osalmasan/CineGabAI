import unittest
from unittest.mock import patch

import numpy as np

import critic_evidence as ce
import skin_review as sr


def sample(frame, color=(180, 132, 110), background=(130, 130, 130)):
    rgb = np.full((200, 200, 3), background, np.uint8)
    rgb[50:150, 50:150] = color
    row = ce.face(rgb, [0.25, 0.25, 0.75, 0.75], frame)
    row["screen"] = "person"
    return row


class TestSkin(unittest.TestCase):
    def test_screen_and_unknown(self):
        rows = [sample(i) for i in range(4)]
        with patch(
            "qwen_review.infer",
            return_value=(["PERSON.", "object", "uncertain", "person and guess"], {}),
        ) as worker:
            sr.screen(rows, [b"image"] * 4, "/local/demo")
        self.assertEqual(str(worker.call_args.kwargs["folder"]), "/local/demo")
        self.assertEqual(
            [r["screen"] for r in rows], ["person", "object", "uncertain", "uncertain"]
        )
        with (
            patch("qwen_review.infer", return_value=([], {})),
            self.assertRaises(ValueError),
        ):
            sr.screen(rows, [b"image"] * 4, "qwen")

    def test_matching_and_abstention(self):
        subject = sample(0, (155, 138, 132))
        peers = [sample(i) for i in range(1, 5)]
        peers[0]["screen"] = "object"
        peers[1]["screen"] = "uncertain"
        flags = ce.compare_faces([subject, *peers], [1, 2, 3, 4])["lower_chroma"]
        self.assertEqual([x["frame"] for x in flags], [0])
        self.assertEqual({x["frame"] for x in flags[0]["controls"]}, {3, 4})
        self.assertLess(flags[0]["delta_chroma"], -10)
        self.assertFalse(ce.compare_faces([subject, *peers], [1])["lower_chroma"])
        self.assertFalse(
            ce.compare_faces([subject, *peers[:-1]], [1, 2, 3])["lower_chroma"]
        )

    def test_different_light_excluded(self):
        target = sample(0)
        for other in (
            sample(1, background=(20, 20, 20)),
            sample(1, (90, 65, 52)),
            sample(1, background=(145, 130, 115)),
        ):
            self.assertIsNone(sr.distance(target, other))
        self.assertIsNotNone(sr.distance(target, sample(1, background=(133, 130, 128))))

    def test_mixed_or_unreliable_cheeks(self):
        rgb = np.full((160, 160, 3), [174, 125, 100], np.uint8)
        rgb[:, 80:] = [70, 42, 32]
        row = ce.face(rgb, [0, 0, 1, 1], 0)
        self.assertIsNone(row["skin"])
        self.assertIn("cheek", row["skin_limit"])
        rgb[:, 80:] = [255, 255, 255]
        self.assertIsNone(ce.face(rgb, [0, 0, 1, 1], 0)["skin"])

    def test_hue_distinct_from_strength(self):
        a, b = sample(1, (180, 120, 105)), sample(2, (180, 147, 105))
        self.assertEqual(a["skin"]["chroma"], b["skin"]["chroma"])
        self.assertNotEqual(a["skin"]["hue_deg"], b["skin"]["hue_deg"])

    def test_no_surround_and_invalidated_comparison(self):
        img = np.full((120, 120, 3), [155, 136, 126], np.uint8)
        self.assertIsNone(ce.face(img, [0, 0, 1, 1], 0)["light"])
        rows = [sample(i) for i in range(4)]
        ce.compare_faces(rows, [1, 2, 3])
        self.assertIn("controls", rows[0])
        rows[0]["screen"] = "object"
        ce.compare_faces(rows, [1, 2, 3])
        self.assertNotIn("controls", rows[0])

    def test_hand_review(self):
        import independent_critic as critic

        candidate = {
            "frame": 5,
            "box": [0, 0, 100, 100],
            "controls": [{"frame": 12}, {"frame": 21}],
        }
        proof = {"measurements": {"comparisons": {"lower_chroma": [candidate]}}}
        good = {
            "decision": "consistent",
            "control": 1,
            "reason": "Matching light and comparable cheeks at frame 21.",
        }
        for entries in (
            [],
            [good, good],
            [dict(good, control=2)],
            [dict(good, decision="pending")],
            [dict(good, reason="Pending")],
        ):
            with self.assertRaises(ValueError):
                critic.check_skin(proof, {"skin_review": entries})
        critic.check_skin(proof, {"skin_review": [good]})
        critic.check_skin(
            proof,
            {
                "skin_review": [
                    {
                        "decision": "nonhuman",
                        "reason": "A printed portrait in the shop.",
                    }
                ]
            },
        )
        critic.check_skin(
            {"measurements": {"comparisons": {"lower_chroma": [{"frame": 1}]}}}, {}
        )

    def test_fractional_threshold(self):
        rows = [sample(i) for i in range(3)]
        for r, c in zip(rows, [30.0, 36.0, 36.1], strict=True):
            r["skin"]["chroma"] = c
        self.assertEqual(sr.controls(rows, [1, 2])[0]["delta_chroma"], -6.05)
