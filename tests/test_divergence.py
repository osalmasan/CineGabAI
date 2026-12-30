import unittest

import divergence as d


class Divergence(unittest.TestCase):
    def test_payoff_and_rhythm(self):
        a = [{"food", "detail"}, {"people"}, {"transit"}, {"nature", "place"}]
        self.assertGreater(d.motive(a, "wonder")[0], d.motive(a[::-1], "wonder")[0])
        b = [{"place"}, {"food"}, {"action"}, {"people"}]
        self.assertGreater(d.motive(b, "warmth")[0], d.motive(b[::-1], "warmth")[0])
        c = [{"city"}, {"food"}, {"people"}, {"city", "people"}]
        self.assertGreater(
            d.motive(c, "nostalgia")[0], d.motive(c[1:] + c[:1], "nostalgia")[0]
        )
        for rhythm in d.RHYTHM.values():
            self.assertEqual(sum(rhythm), 144)
            self.assertLessEqual(max(rhythm), 40)

    def test_diverse_safe_candidates(self):
        def row(seq, flags=()):
            return (
                0,
                [{"id": k} for k in seq],
                [],
                [],
                [{"flags": list(flags), "penalty": 0}] * 3,
            )

        base = row("abcd")
        unsafe = row("bcda", ["gesture in progress"])
        groups = {
            "a": {"nature"},
            "b": {"food"},
            "c": {"people"},
            "d": {"action"},
            "e": {"place"},
        }
        labels = lambda s: groups[s["id"]]
        self.assertFalse(d.select(base, [base, unsafe], labels, "wonder"))
        picks = d.select(
            base,
            [base, row("bcde"), row("ceba"), row("dceb"), row("baec")],
            labels,
            "wonder",
        )
        self.assertEqual(len(picks), 2)
        self.assertEqual(len({tuple(s["id"] for s in r[0][1]) for r in picks}), 2)
        self.assertFalse(d.select(base, [row("bcde")], lambda s: set(), "warmth"))
