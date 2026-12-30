import unittest

import narrative
import story_first as story


def scene(*tags):
    return [
        {
            "name": str(i),
            "tags": set(t.split()),
            "groups": narrative.themes(set(t.split())),
            "cue": None,
        }
        for i, t in enumerate(tags)
    ]


class StoryFirst(unittest.TestCase):
    def test_order(self):
        good = scene("market", "cooking", "dish")
        broken = scene("market", "cooking", "portrait", "dish")
        self.assertGreater(story.evaluate(good)[0], story.evaluate(broken)[0])
        self.assertGreater(story.evaluate(good)[0], story.evaluate(good[::-1])[0])
        self.assertEqual(story.evaluate(good)[1]["idea"], "preparation to serving")

    def test_false_return(self):
        unrelated = scene("beach", "vendor", "beach")
        self.assertTrue(story.evaluate(unrelated)[1]["gaps"])
        self.assertEqual(
            story.evaluate(scene("sky", "sky", "sky"))[1]["idea"], "open montage"
        )

    def test_reveal(self):
        rows = scene("lantern detail", "lantern sign", "lantern street")
        _, outline = story.evaluate(rows)
        self.assertEqual(outline["motif"], "lantern")
        self.assertEqual(outline["idea"], "detail to setting")
        self.assertEqual(outline["turn"], "1")
        self.assertFalse(outline["gaps"])
