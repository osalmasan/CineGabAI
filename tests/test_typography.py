import unittest

try:
    import av
except ImportError:
    av = None
if av:
    import numpy as np

    import typography as ty


@unittest.skipUnless(av, "media analysis")
class Typography(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(ty.STYLES), 10)
        self.assertEqual(len(ty.EFFECTS), 12)
        for style in ty.STYLES:
            plan = ty.plan(
                style,
                'A "night"',
                "2026",
                [9, 23, 100, 145],
                180,
                30,
                [0.12, 0.18, 0.88, 0.32],
            )
            self.assertIn("TextPlus", ty.setting(plan))
            self.assertEqual(plan["keys"][0], 9)
            self.assertGreaterEqual(plan["keys"][2] - plan["keys"][1], 45)

    def test_protect(self):
        frames = np.zeros((8, 90, 160, 3), dtype=np.uint8)
        frames[:, :30] = 220
        box = ty.place(frames, [[0, 0, 1, 0.35]])
        self.assertGreater(box[1], 0.35)
        with self.assertRaises(ValueError):
            ty.place(frames, [[0, 0, 1, 1]])

    def test_onsets(self):
        wave = np.zeros(48000)
        wave[24000:24500] = 1
        self.assertIn(15, ty.attacks(wave, 48000, 30))

    def test_readability(self):
        clean = np.zeros((6, 90, 160, 3), dtype=np.uint8)
        title = clean.copy()
        title[:, 35:45, 32:100] = 255
        self.assertGreater(ty.check(clean, title, [0, 6])["contrast"], 10)
        self.assertFalse(ty.check(clean, clean, [0, 6])["pass"])
        title[:, :, :5] = 255
        self.assertFalse(ty.check(clean, title, [0, 6])["pass"])

    def test_spacing(self):
        mask = np.zeros((180, 320), bool)
        mask[65:110, 120:190] = 1
        mask[123:130, 110:200] = 1
        self.assertTrue(ty.separated(mask, 127))
        mask[109:128, 145:150] = 1
        self.assertFalse(ty.separated(mask, 127))

    def test_stagger_and_unicode(self):
        p = ty.plan(
            "dream",
            "São Paulo",
            "May",
            [14, 48, 90, 176],
            180,
            30,
            [0.1, 0.25, 0.9, 0.75],
        )
        self.assertEqual(p["stagger"], [48, 90])
        self.assertIn("São", ty.setting(p))
        self.assertIn("Book Italic", ty.setting(p))
        with self.assertRaises(ValueError):
            ty.plan("dream", "Too short", "", [], 10, 30, [0, 0, 1, 1])

    def test_reference_onset(self):
        video = np.zeros((90, 180, 320, 3), dtype=np.uint8)
        video[31:, 80:90, 120:200] = 255
        self.assertEqual(ty.bright_onset(video, [0.3, 0.4, 0.7, 0.6]), 31)
        self.assertIsNone(ty.bright_onset(video, [0, 0, 0.1, 0.1]))

    def test_film_harmony(self):
        frames = np.full((90, 90, 160, 3), 24, dtype=np.uint8)
        measure = lambda family, face, text: sum(1 if c == "W" else 0.45 for c in text)

        def make(role, text="Hong Kong", mood="nostalgic", previous=None):
            return ty.direct(
                frames,
                30,
                text,
                "NOVEMBER 2026",
                [],
                role,
                mood,
                previous,
                [],
                None,
                measure,
            )

        first = make("opening")
        next_title = make("chapter", "Taipei", None, first)
        self.assertEqual(first["system"], next_title["system"])
        self.assertLess(next_title["size"], first["size"])
        self.assertGreaterEqual(first["size"], first["detail_size"] * 2)
        self.assertEqual(first["ink"], next_title["ink"])
        self.assertNotIn("SecondWord", ty.setting(first))
        self.assertIn(first["secondary"], ty.setting(next_title))
        self.assertNotEqual(first["font"], make("opening", mood="energetic")["font"])
        with self.assertRaises(ValueError):
            make("chapter", mood="energetic", previous=first)
        with self.assertRaises(ValueError):
            make("opening", "W" * 50)
        frames[::2] = 255
        with self.assertRaises(ValueError):
            make("opening")

    def test_harmony_protects_subject(self):
        frames = np.zeros((120, 90, 160, 3), dtype=np.uint8)
        frames[:, :, 80:] = 250
        p = ty.direct(
            frames,
            30,
            "Oslo",
            "",
            [],
            "location",
            "quiet",
            None,
            [[0, 0, 0.5, 1]],
            None,
            lambda *args: 2,
        )
        self.assertGreaterEqual(p["box"][0], 0.5)
        self.assertEqual(p["ink"], p["system"]["dark"])
        self.assertTrue(p["why"])

    def test_letterbox_and_motion(self):
        frames = np.full((100, 90, 160, 3), 35, dtype=np.uint8)
        frames[:, :12] = frames[:, -12:] = 0

        def build(box=None):
            return ty.direct(
                frames,
                30,
                "Tokyo",
                "MAY",
                [10],
                "opening",
                "energetic",
                None,
                [],
                box,
                lambda *args: 2,
            )

        with self.assertRaises(ValueError):
            build([0.1, 0.5, 0.9, 0.86])
        self.assertEqual(build()["motion"], "punch")
        frames[::2, 12:-12] = 100
        self.assertEqual(build()["motion"], "fade")
