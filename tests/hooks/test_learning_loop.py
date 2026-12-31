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

    def kept(self, floor, old_rate, new_rate, runs=300):
        """How often a yes/no result with these true rates ends as KEEP."""
        rng, wins = random.Random(11), 0
        n = floor * loop.LOOKS
        for _ in range(runs):
            old, new = ([float(rng.random() < p) for _ in range(n)] for p in (old_rate, new_rate))
            wins += self.word(old, new, floor=floor) == "KEEP"
        return wins / runs

    def test_a_real_win_on_a_rare_outcome_is_kept(self):
        self.assertLess(self.kept(30, 0.05, 0.10), 0.2)  # what the smallest test can do
        floor = loop.floor_for(0.05, 0.05)
        self.assertGreater(self.kept(floor, 0.05, 0.10), 0.75)
        self.assertLess(self.kept(floor, 0.05, 0.05), 0.03)

    def test_the_size_fits_the_gain(self):
        self.assertEqual(loop.floor_for(0.3, 0.6), loop.FLOOR)  # a huge gain needs no more than the floor
        self.assertGreater(loop.floor_for(0.05, 0.02), loop.floor_for(0.05, 0.05))
        for rate in (0.02, 0.05, 0.2, 0.5):
            for floor in (30, 100, 400):
                seen = loop.smallest_gain(rate, floor)
                if seen is not None:
                    self.assertLessEqual(loop.floor_for(rate, seen), floor + 1)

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

    def test_start_sizes_a_yes_or_no_test_and_says_what_it_can_see(self):
        code, said = self.start("shorter opener", "--rate", "0.05", "--see", "0.05")
        self.assertEqual(code, 0, said)
        floor = loop.read(self.file)[0]["floor"]
        self.assertEqual(floor, loop.floor_for(0.05, 0.05))
        self.assertIn(f"{floor * loop.LOOKS} results each way", said)
        self.assertIn("5% to 10%", said)

    def test_start_warns_when_the_test_is_too_small_for_the_rate(self):
        _, said = self.start("shorter opener", "--rate", "0.05")
        self.assertIn("5% to ", said)
        self.assertIn("smaller gain will probably be dropped", said)

    def test_start_without_a_rate_says_small_gains_are_missed(self):
        self.assertIn("--rate", self.start()[1])

    def test_a_floor_below_what_the_gain_needs_is_refused(self):
        code, said = self.start("shorter opener", "--rate", "0.05", "--see", "0.05", "--floor", "40")
        self.assertEqual(code, 2)
        self.assertIn(str(loop.floor_for(0.05, 0.05)), said)

    def test_a_rate_must_be_possible(self):
        for args in (("--rate", "0"), ("--rate", "1.2"), ("--rate", "nan"), ("--rate", "0.9", "--see", "0.2"), ("--see", "0.1"),
                     ("--rate", "0.1", "--see", "0.02", "--gain", "0.05"),
                     ("--rate", "0.1", "--see", "0.2", "--lower-is-better")):
            with self.subTest(args):
                self.assertEqual(self.start("x", *args)[0], 2)

    def test_a_drop_for_want_of_proof_says_what_it_could_have_seen(self):
        _, why = loop.verdict(TEST, rows([1.0] * 5 + [0.0] * 85, [1.0] * 9 + [0.0] * 81))
        self.assertIn("smaller gain than", why)

    def test_cannot_close_early_without_saying_so(self):
        self.start()
        self.assertIn("no verdict yet", self.run_loop("close", "--lesson", "it won")[1])
        self.assertIn("STOPPED", self.run_loop("close", "--lesson", "unknown", "--stop", "the feed was dead")[1])


if __name__ == "__main__":
    unittest.main()
