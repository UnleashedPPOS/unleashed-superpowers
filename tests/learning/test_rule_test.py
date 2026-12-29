"""scripts/rule_test.py: old vs new rule wording, keep the winner. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import rule_test  # noqa: E402

SPEC = {"old": "Old rule wording.", "new": "New rule.", "cases": [{"prompt": "go", "must": ["done"], "must_not": ["shall i"]}]}
ALL = {"BEDROCK_API_KEY": "b", "GROQ_API_KEY": "g", "ANTHROPIC_API_KEY": "a"}


def fake(replies, calls=None, fail=()):
    def transport(url, headers, body):
        if calls is not None:
            calls.append((url, body))
        if any(h in url for h in fail):
            raise urllib.error.HTTPError(url, 402, "no credit", {}, None)
        system = body["messages"][0]["content"]
        key = "new" if "New rule." in system else "old"
        return {"choices": [{"message": {"content": replies[key]}, "finish_reason": "stop"}]}
    return transport


def quiet(*a, **k):
    with redirect_stderr(io.StringIO()):
        return rule_test.run(*a, **k)


class RuleTest(unittest.TestCase):
    def test_no_key_is_unchecked_and_makes_no_call(self):
        calls = []
        r = quiet(SPEC, env={}, transport=fake({}, calls))
        self.assertEqual((r["verdict"], calls), ("unchecked", []))

    def test_better_wording_wins_either_way(self):
        good, bad = "done", "shall I?"
        self.assertEqual(quiet(SPEC, env=ALL, transport=fake({"old": bad, "new": good}))["verdict"], "new")
        self.assertEqual(quiet(SPEC, env=ALL, transport=fake({"old": good, "new": bad}))["verdict"], "old")

    def test_ties_and_double_failure(self):
        self.assertEqual(rule_test.decide("short", "much longer", 2, 2), "old")
        self.assertEqual(rule_test.decide("much longer", "short", 2, 2), "new")
        self.assertEqual(rule_test.decide("", "brand new", 2, 2), "new")
        self.assertEqual(rule_test.decide("a", "b", 0, 0), "neither")

    def test_failover_reruns_both_wordings_on_one_provider(self):
        calls = []
        r = quiet(SPEC, repeats=1, env=ALL, transport=fake({"old": "done", "new": "done"}, calls, fail=("bedrock",)))
        self.assertEqual(r["provider"], "groq")
        self.assertEqual([("groq" in u) for u, _ in calls], [False, True, True])

    def test_all_providers_failing_is_unchecked(self):
        r = quiet(SPEC, env=ALL, transport=fake({}, fail=("bedrock", "groq", "anthropic")))
        self.assertEqual(r["verdict"], "unchecked")
        self.assertIn("HTTP 402", r["reason"])

    def test_only_allowed_providers_and_request_quirks(self):
        hosts = [p[2].split("/")[2] for p in rule_test.PROVIDERS]
        self.assertEqual(hosts, ["bedrock-runtime.eu-west-2.amazonaws.com", "api.groq.com", "api.anthropic.com"])
        calls = []
        quiet(SPEC, repeats=1, env={"ANTHROPIC_API_KEY": "a"}, transport=fake({"old": "done", "new": "done"}, calls))
        self.assertFalse({"temperature", "top_p", "response_format"} & set(calls[0][1]))

    def test_cut_off_reply_fails_over(self):
        def cut(url, headers, body):
            return {"choices": [{"message": {"content": "done"}, "finish_reason": "length"}]}
        self.assertEqual(quiet(SPEC, env=ALL, transport=cut)["verdict"], "unchecked")

    def test_apply_keeps_the_winner(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.md")
            spec = {**SPEC, "home": "r.md"}
            open(path, "w").write("# r\nNew rule.\n")
            self.assertTrue(rule_test.apply(spec, "old", root=d))
            self.assertEqual(open(path).read(), "# r\nOld rule wording.\n")
            self.assertFalse(rule_test.apply(spec, "old", root=d))
            self.assertTrue(rule_test.apply(spec, "new", root=d))
            self.assertEqual(open(path).read(), "# r\nNew rule.\n")
            self.assertFalse(rule_test.apply(spec, "unchecked", root=d))
            with self.assertRaises(ValueError):
                rule_test.apply({**spec, "home": "../x.md"}, "old", root=d)

    def test_a_tie_never_reverts_a_correction_already_in_the_file(self):
        # Both wordings pass, so the test proved nothing against the user's longer, corrected rule.
        with tempfile.TemporaryDirectory() as d:
            home, case = os.path.join(d, "r.md"), os.path.join(d, "c.json")
            spec = {**SPEC, "old": "Short.", "new": "New rule. With the limit that was asked for.", "home": "r.md"}
            open(home, "w").write("# r\n" + spec["new"] + "\n")
            open(case, "w").write(json.dumps(spec))
            out = io.StringIO()
            with mock.patch.object(rule_test, "ROOT", d), redirect_stdout(out), redirect_stderr(io.StringIO()):
                rule_test.main([case, "--apply"], env=ALL, transport=fake({"old": "done", "new": "done"}))
            self.assertIn(spec["new"], open(home).read())
            self.assertIn("tie", out.getvalue())

    def test_shipped_cases_are_valid(self):
        for name in os.listdir(rule_test.CASES):
            with open(os.path.join(rule_test.CASES, name)) as f:
                spec = json.load(f)
            rule_test.validate(spec)
            with open(os.path.join(ROOT, spec["home"])) as f:
                self.assertIn(spec["new"], f.read().split("\n"), name)

    def test_cli_reports_unchecked(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = rule_test.main(["permission-question-in-reply"], env={})
        self.assertEqual(code, 3)
        self.assertIn("unchecked", out.getvalue())


if __name__ == "__main__":
    unittest.main()
