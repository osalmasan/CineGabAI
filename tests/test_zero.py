import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import zero_sfx as z


class Zero(unittest.TestCase):
    def test_sources(self):
        for suffix in ["licenses/by-sa/4.0", "licenses/by-nc/4.0", "licenses/by/4.0/fake", ""]:
            self.assertIsNone(z.license_of("https://creativecommons.org/" + suffix))
        self.assertIsNone(z.license_of("https://fake.test/licenses/by/4.0"))
        self.assertEqual(
            z.license_of("http://creativecommons.org/publicdomain/zero/1.0/deed.en"), "CC0"
        )
        self.assertEqual(z.license_of("https://creativecommons.org/licenses/by/4.0/"), "CC-BY")
        self.assertFalse(
            z.safe("https://cdn.freesound.org.evil.test/previews/file.mp3", "freesound")
        )
        self.assertFalse(
            z.safe("https://upload.wikimedia.org/wikipedia/commons/a/file.mp4", "commons")
        )

    def test_collection(self):
        for key in z.KIT:
            x = z.synth(key, 1)
            self.assertEqual(x.shape[1], 2)
            self.assertTrue(0.05 < abs(x).max() < 0.99)
            self.assertTrue(np.array_equal(x, z.synth(key, 1)))
            self.assertFalse(np.array_equal(x, z.synth(key, 2)))

    def test_gap(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(z.s, "library", side_effect=AssertionError):
                used = set()
                r = z.choose(folder, "pulse", used)
                used.add(r["sha"])
                self.assertNotEqual(r["sha"], z.choose(folder, "pulse", used)["sha"])
                self.assertIsNone(z.choose(folder, "unknown", used))
                self.assertEqual(z.choose(folder, "pulse", set())["sha"], r["sha"])
                Path(r["path"]).write_bytes(b"corrupt")
                with self.assertRaises(ValueError):
                    z.choose(folder, "pulse", set())

    def test_harvest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(z.s, "decode", return_value=np.zeros((96000, 2))):
                self.assertEqual(z.harvest(root, Path("clip.mov")), [])
            with patch.object(
                z.s, "decode", return_value=np.random.default_rng(0).normal(0, 0.04, (96000, 2))
            ):
                row = z.harvest(root, Path("clip.mov"))[0]
            self.assertEqual(z.choose(root, "air", set())["license"], "generated")
            z.accept(root, row["id"], "air")
            self.assertEqual(z.choose(root, "air", set())["license"], "user-local")

    def test_cache_credit_and_network_isolation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = (
                "Gravel",
                "Recorder",
                "https://commons.wikimedia.org/wiki/File:Gravel.ogg",
                "https://upload.wikimedia.org/wikipedia/commons/1/11/Gravel.ogg",
                "https://creativecommons.org/licenses/by/4.0/",
            )
            with patch.object(
                z, "lookup", return_value=[meta, (*meta[:4], meta[-1].replace("by", "by-sa"))]
            ) as lookup:
                results = z.discover(root, "commons", "step")
                self.assertEqual(z.discover(root, "commons", "step"), results)
                self.assertEqual(len(results), 1)
                lookup.assert_called_once()
            with (
                patch.object(z, "read", return_value=b"fixture") as fetch,
                patch.object(z.s, "decode", return_value=z.synth("step", 1)),
            ):
                row = z.fetch(root, results[0])
                self.assertEqual(row, z.fetch(root, results[0]))
                fetch.assert_called_once()
                self.assertIn("Recorder", row["credit"])
                self.assertIn(meta[-1], row["credit"])
            z.accept(root, row["id"], "step")
            plan = {
                "frames": 90,
                "fps": 30,
                "protect": [[0, 4]],
                "cues": [{"frame": 32, "intent": "step"}],
            }
            with (
                patch.object(z.s, "library", side_effect=AssertionError),
                patch.object(
                    z.s, "decode", side_effect=[np.zeros((144000, 2)), z.synth("step", 1)]
                ),
            ):
                plan["cues"][0]["id"] = z.propose(root, plan)[0]["id"]
                z.mix(root, plan, None, root / "proof")
            self.assertIn(meta[-1], (root / "proof/credits.txt").read_text())

    def test_bad_source(self):
        with self.assertRaises(ValueError):
            z.discover(Path("."), "commons", "personal file name")
        self.assertFalse(z.safe("https://cdn.freesound.org/previews/../invalid.wav", "freesound"))

    def test_offline_lock_and_hyperframes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = {
                "fps": 30,
                "frames": 90,
                "protect": [],
                "cues": [{"frame": 32, "origin": "whip"}, {"frame": 73, "origin": "picture"}],
            }
            with patch.object(z, "read", side_effect=AssertionError):
                rows = z.propose(root, p)
                self.assertEqual(rows[0]["source"], "generated")
                self.assertIsNone(rows[1]["id"])
                with patch.object(z, "synth", side_effect=AssertionError):
                    self.assertEqual(z.propose(root, p), rows)
                with patch.object(z.s, "decode", return_value=np.zeros((144000, 2))):
                    self.assertRaises(ValueError, z.mix, root, p, None, root / "proof")
