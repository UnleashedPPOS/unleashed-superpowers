"""The learning loop: one change at a time, a floor on sample size, and no winner from luck."""
import contextlib
import io
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "skills", "learning-loop", "scripts"))
import loop  # noqa: E402

TEST = {"type": "start", "test": 1, "change": "shorter opener", "lower_is_better": False, "floor": 30, "gain": 0.0}


def rows(old, new):
    out = []
    for arm, scores in (("old", old), ("new", new)):
        out += [{"type": "result", "id": f"{arm}{i}", "arm": arm, "score": s} for i, s in enumerate(scores)]
    return out


def noisy(rng, centre, n):
    return [rng.gauss(centre, 1) for _ in range(n)]


class Verdict(unittest.TestCase):
    def word(self, old, new, **change):
        return loop.verdict({**TEST, **change}, rows(old, new))[0]

    def test_floor(self):
        self.assertEqual(self.word([0] * 29, [1] * 29), "NOT YET")
        self.assertEqual(self.word([0] * 200, [1] * 29), "NOT YET")
        self.assertEqual(self.word([0] * 30, [1] * 30), "KEEP")

    def test_keep_and_drop(self):
        rng = random.Random(1)
        self.assertEqual(self.word(noisy(rng, 0, 90), noisy(rng, 2, 90)), "KEEP")
        self.assertEqual(self.word(noisy(rng, 2, 90), noisy(rng, 0, 90)), "DROP")
        self.assertEqual(self.word(noisy(rng, 2, 90), noisy(rng, 0, 90), lower_is_better=True), "KEEP")
        self.assertEqual(self.word(noisy(rng, 0, 90), noisy(rng, 2, 90), gain=5), "DROP")

    def test_no_clear_gain_ends_as_a_drop(self):
        same = [0, 1] * 45
        self.assertEqual(self.word(same[:30], same[:30]), "KEEP TESTING")
        self.assertEqual(self.word(same, same), "DROP")

    def test_a_lucky_streak_in_one_half_is_not_a_win(self):
        self.assertEqual(self.word([0.0] * 30, [3.0] * 15 + [-0.1] * 15), "KEEP TESTING")

    def test_identical_ways_rarely_win_even_when_checked_after_every_result(self):
        rng = random.Random(7)
        wins = 0
        for _ in range(400):
            old, new = noisy(rng, 0, 90), noisy(rng, 0, 90)
            wins += any(self.word(old[:n], new[:n]) == "KEEP" for n in (30, 45, 60, 75, 90))
        self.assertLess(wins, 400 * 0.03)

    def test_harm_drops_at_once(self):
        self.assertEqual(loop.verdict(TEST, [{"type": "harm", "why": "emailed the wrong person"}])[0], "DROP")


class CommandLine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "learn", "opener.jsonl")

    def run_loop(self, cmd, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = loop.main([cmd, self.file, *args])
        return code, out.getvalue()

    def start(self, change="shorter opener", *args):
        return self.run_loop("start", "--change", change, "--measure", "reply in 7 days", *args)

    def test_whole_loop(self):
        self.assertEqual(self.start("shorter opener", "--floor", "10")[0], 2)
        self.assertEqual(self.start()[0], 0)
        self.assertIn("one change at a time", self.start("new colour")[1])
        arms = set()
        for i in range(90):
            arm = self.run_loop("arm", "--id", f"c{i}")[1].strip()
            arms.add(arm)
            self.assertEqual(self.run_loop("record", "--id", f"c{i}", "--score", "1" if arm == "new" else "0")[0], 0)
        self.assertEqual(arms, {"old", "new"})
        self.assertIn("already recorded", self.run_loop("record", "--id", "c1", "--score", "1")[1])
        self.assertIn("real number", self.run_loop("record", "--id", "zz", "--score", "nan")[1])
        self.assertTrue(self.run_loop("verdict")[1].startswith("KEEP:"))
        self.assertEqual(self.run_loop("close", "--lesson", "short openers get replies")[0], 0)
        self.assertIn("short openers get replies", self.run_loop("history")[1])
        self.assertIn("Tried before: KEEP", self.start()[1])

    def test_cannot_close_early_without_saying_so(self):
        self.start()
        self.assertIn("no verdict yet", self.run_loop("close", "--lesson", "it won")[1])
        self.assertIn("STOPPED", self.run_loop("close", "--lesson", "unknown", "--stop", "the feed was dead")[1])


if __name__ == "__main__":
    unittest.main()
