import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import sound_layer as s


class Sound(unittest.TestCase):
    def test_rights(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            s.write(root / "hit.wav", np.zeros((4800, 2)))
            r = {"file": "hit.wav", "source": "field", "license": "CC-BY"}
            for change in [
                {},
                {"license": "unknown"},
                {"license": "CC0", "file": "../hit.wav"},
                {"license": "user-local", "source": ""},
            ]:
                with self.assertRaises(ValueError):
                    s.clear(root, r | change)
            self.assertEqual(s.clear(root, r | {"credit": "author"}), root / "hit.wav")

    def test_sync_protection_and_headroom(self):
        clean = np.ones((48000, 2)) * 0.84
        x = np.zeros_like(clean)
        x[15000:24000] = 0.8
        x[34000] = 0.9
        out = s.protect(clean, [x], [[10, 15]], 30)[0]
        self.assertFalse(out[16000:24000].any())
        self.assertLessEqual((out + clean).max(), 0.96)
        self.assertGreater(out[34000, 0], 0)
        self.assertEqual(clean.max(), 0.84)

    def test_silent_visual_and_timing(self):
        self.assertIsNone(s.hyper({"effect": "dust", "cue": 10, "silent": True}))
        self.assertEqual(s.hyper({"effect": "grid", "cue": 10, "silent": True})["frame"], 10)
        self.assertEqual(s.sample(30000, "30000/1001"), 48048000)
        with self.assertRaises(ValueError):
            s.protect(np.zeros((48, 2)), [], [[9, 4]], 30)

    def test_cache_and_repetition(self):
        rows = [{"sha": str(i), "file": str(i)} for i in range(5)]
        self.assertEqual([r["file"] for r in s.shortlist(rows, {"0"})], ["1", "2", "3"])

    def test_library_first_multiple_roots(self):
        import json
        from unittest.mock import patch

        with TemporaryDirectory() as tmp, patch.object(s, "DB", Path(tmp) / "private.json"):
            self.assertTrue(s.status(s.library())["first_use"])
            for i in range(3):
                root = Path(tmp) / str(i)
                root.mkdir()
                s.write(root / "hit.wav", np.zeros((4800, 2)) + i * 0.01)
                if i == 2:
                    (root / "rights.json").write_text(
                        json.dumps([{"file": "hit.wav", "source": "mic", "license": "user-local"}])
                    )
                s.register(root, "pack", i == 2)
            self.assertEqual(s.status(s.library())["primary"], 2)
            self.assertEqual(s.status(s.library())["libraries"], 3)
            s.register(root, "pack", True)
            self.assertEqual(len(s.library()["rows"]), 3)

    def test_muted_layers_leave_base_intact(self):
        base = np.zeros((48000, 2))
        stems = s.protect(base, [base + 0.2, base - 0.1], [[0, 30]], 30)
        self.assertFalse(np.any(sum(stems)))

    def test_first_use_decline_and_offline_library(self):
        from unittest.mock import patch

        with TemporaryDirectory() as tmp, patch.object(s, "DB", Path(tmp) / "private.json"):
            self.assertFalse(s.no_library()["first_use"])
            root = Path(tmp) / "pack"
            root.mkdir()
            s.write(root / "one.wav", np.ones((900, 2)) * 0.03)
            s.register(root, "local", False)
            self.assertRaises(ValueError, s.no_library)
            root.rename(Path(tmp) / "away")
            self.assertEqual(s.status(s.library())["unavailable"], 1)
            with self.assertRaises(ValueError):
                s.candidates(s.library(), "whoosh", set(), False)

    def test_primary_only_and_repeat(self):
        rows = [
            {"file": "soft.wav", "tags": "", "fallback": False, "sha": "a"},
            {"file": "soft whoosh.wav", "tags": "", "fallback": True, "sha": "b"},
        ]
        db = {"rows": rows}
        self.assertEqual(s.candidates(db, "whoosh", set(), False), rows[:1])
        self.assertEqual(s.candidates(db, "whoosh", set(), True), rows[1:])
        self.assertRaises(ValueError, s.candidates, db, "whoosh", {"a"}, False)
