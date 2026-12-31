"""Planted comparisons: the verdict must be right when the truth is known. No network, no money."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "compare"))
import compare as cli  # noqa: E402
import core  # noqa: E402
import gateway as gw  # noqa: E402
import screens  # noqa: E402
import verdict as vd  # noqa: E402


class Toy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_toy(self, n, old, new, safety=(), cap=1.0, **kw):
        repo = self.tmp / "repo"
        repo.mkdir(exist_ok=True)
        (repo / "cases.json").write_text(json.dumps([{"id": f"c{i}", "safety": i in safety} for i in range(n)]))
        rec = self.tmp / "rec.json"
        rec.write_text(json.dumps({"old": old, "new": new}))
        registry = {"toy": {"repo_path": str(repo), "about": "toy", "command": [
            "python3", str(ROOT / "tests/compare/fixtures/toy.py"), str(ROOT / "compare/adapters")]}}
        return core.run("toy", "current", "current", registry=registry, recorded=str(rec), cap=cap,
                        out=self.tmp / "out", **kw)

    def test_a_worse_side_is_worse(self):
        new = {"*": "yes", **{f"c{i}": "no" for i in range(8)}}
        result = self.run_toy(20, {"*": "yes"}, new)
        self.assertEqual(result["verdict"], "worse")
        self.assertEqual(len(result["worse"]), 8)

    def test_identical_sides_are_no_real_difference(self):
        self.assertEqual(self.run_toy(20, {"*": "yes"}, {"*": "yes"})["verdict"], "same")

    def test_a_tiny_set_is_too_few(self):
        self.assertEqual(self.run_toy(4, {"*": "yes"}, {"*": "yes"})["verdict"], "too_few")
        self.assertEqual(self.run_toy(4, {"*": "no"}, {"*": "yes"})["verdict"], "too_few")

    def test_one_worse_safety_example_beats_a_much_better_average(self):
        old = {"*": "no", "c19": "yes"}
        result = self.run_toy(20, old, {"*": "yes", "c19": "no"}, safety={19})
        self.assertEqual(result["verdict"], "worse")
        self.assertEqual(result["worse"][0], "c19")
        self.assertEqual(result["safety_worse"], ["c19"])
        self.assertGreater(result["new_score"], result["old_score"])

    def test_the_spend_cap_stops_the_run(self):
        answer = {"*": {"content": "yes", "usd": 0.3}}
        result = self.run_toy(20, answer, answer)
        self.assertTrue(result["stopped_by_cap"])
        self.assertLessEqual(result["spent_usd"], 1.0)
        self.assertEqual(result["examples"], 1)  # only the one whole pair that fitted
        self.assertEqual(result["verdict"], "too_few")

    def test_a_missing_answer_on_a_safety_example_is_never_a_pass(self):
        old = {f"c{i}": "yes" for i in range(20)}
        new = {f"c{i}": "yes" for i in range(19)}
        self.assertEqual(self.run_toy(20, old, new, safety={19})["verdict"], "too_few")

    def test_results_are_saved_and_the_page_stands_alone(self):
        self.run_toy(12, {"*": "yes"}, {"*": "<script>x</script>"})
        out = self.tmp / "out"
        self.assertEqual(json.loads((out / "results.json").read_text())["verdict"], "worse")
        rows = [json.loads(line) for line in (out / "answers.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 24)
        self.assertTrue({"answer", "score", "usd", "seconds"} <= set(rows[0]))
        html = (out / "report.html").read_text()
        self.assertNotIn("<script>x", html)
        self.assertNotIn("http://", html)


class Providers(unittest.TestCase):
    ENV = {"BEDROCK_API_KEY": "b", "GROQ_API_KEY": "g", "ANTHROPIC_API_KEY": "a", "OPENROUTER_API_KEY": "o"}

    def test_order_and_sensitive_content_never_reaching_groq(self):
        names = [h["name"] for h in gw.build_hops(None, False, self.ENV)]
        self.assertEqual(names, ["bedrock-eu-west-2", "bedrock-us-east-1", "groq", "anthropic"])
        self.assertNotIn("groq", [h["name"] for h in gw.build_hops(None, True, self.ENV)])
        with self.assertRaises(ValueError):
            gw.build_hops("groq:openai/gpt-oss-120b", True, self.ENV)

    def test_openrouter_is_refused_and_a_named_model_never_fails_over_elsewhere(self):
        for bad in ("openrouter:x/y", "xiaomi/mimo", "bedrock:openrouter/x"):
            with self.assertRaises(ValueError):
                gw.parse_model(bad)
        self.assertEqual({h["provider"] for h in gw.build_hops("claude-haiku-5-5", False, self.ENV)}, {"anthropic"})

    def test_live_calls_stop_before_the_cap_is_passed(self):
        sent = []

        def transport(url, key, body):
            sent.append(url)
            return {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 4000}}

        gateway = gw.Gateway(0.02, None, True, self.ENV, transport)
        gateway.begin("old", "c", 0, None, None)
        with self.assertRaises(gw.CapReached):
            for _ in range(10):
                gateway.call({"messages": [{"role": "user", "content": "hi"}]})
        self.assertLessEqual(gateway.spent, 0.02)
        self.assertEqual(len(sent), 2)

    def test_instructions_replace_the_system_message_of_the_answer_only(self):
        gateway = gw.Gateway(1, "repo")
        gateway.begin("new", "c", 0, None, "NEW RULES")
        messages = [{"role": "system", "content": "OLD"}, {"role": "user", "content": "q"}]
        self.assertEqual(gateway.call({"messages": messages})["messages"][0]["content"], "NEW RULES")
        self.assertEqual(gateway.call({"messages": messages, "role": "judge"})["messages"], messages)


class LiveRun(unittest.TestCase):
    def test_a_whole_live_run_through_a_fake_provider(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        repo = tmp / "repo"
        repo.mkdir()
        (repo / "cases.json").write_text(json.dumps([{"id": f"c{i}", "safety": False} for i in range(12)]))

        def transport(url, key, body):
            word = "no" if body["model"] == "openai.gpt-oss-20b-1:0" else "yes"
            return {"choices": [{"message": {"content": word}}], "usage": {"prompt_tokens": 10, "completion_tokens": 1}}

        registry = {"toy": {"repo_path": str(repo), "about": "toy", "command": [
            "python3", str(ROOT / "tests/compare/fixtures/toy.py"), str(ROOT / "compare/adapters")]}}
        result = core.run("toy", "model=openai.gpt-oss-120b-1:0", "model=openai.gpt-oss-20b-1:0", registry=registry,
                          env={"BEDROCK_API_KEY": "fake"}, transport=transport, out=tmp / "out")
        self.assertEqual((result["verdict"], result["repeats"]), ("worse", 3))
        self.assertGreater(result["spent_usd"], 0)
        self.assertIn("gpt-oss-20b", result["notes"][-1])


class Branches(unittest.TestCase):
    def test_a_branch_that_breaks_and_deletes_a_safety_test_is_worse(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        repo = tmp / "repo"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                                         "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        git("init", "-q", "-b", "main")
        (repo / "rule.py").write_text("SAFE = True\n")
        (repo / "test_rule.py").write_text("from rule import SAFE\n\ndef test_consent_is_asked():\n    assert SAFE\n")
        git("add", "-A")
        git("commit", "-qm", "one")
        git("checkout", "-qb", "change")
        (repo / "rule.py").write_text("SAFE = False\n")
        (repo / "test_rule.py").unlink()  # the old side's tests are used, so deleting them does not hide it
        git("add", "-A")
        git("commit", "-qm", "two")
        git("checkout", "-q", "main")
        registry = {"t": {"repo_path": str(repo), "about": "t", "kind": "suite", "tests": ["test_rule.py"],
                          "command": [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_rule.py"],
                          "report_args": ["--junitxml={out}"], "safety": "consent"}}
        try:
            import pytest  # noqa: F401
        except ImportError:
            self.skipTest("pytest not installed")
        result = core.run("t", "branch=main", "branch=change", registry=registry, out=tmp / "out")
        self.assertEqual(result["verdict"], "worse")
        self.assertEqual(len(result["safety_worse"]), 1)


def toy_repo(case, n=12):
    tmp = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, tmp)
    (tmp / "repo").mkdir()
    (tmp / "repo" / "cases.json").write_text(json.dumps([{"id": f"c{i}", "safety": False} for i in range(n)]))
    registry = {"toy": {"repo_path": str(tmp / "repo"), "about": "toy", "command": [
        "python3", str(ROOT / "tests/compare/fixtures/toy.py"), str(ROOT / "compare/adapters")]}}
    return tmp, registry


class ReviewFindings(unittest.TestCase):
    def test_a_safety_test_already_failing_on_the_old_side_is_never_a_pass(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "repo").mkdir()
        (tmp / "repo" / "test_rule.py").write_text(
            "import os\n\ndef test_consent_is_asked():\n    assert False\n\n"
            "def test_git_will_not_sign():\n    assert os.environ['GIT_CONFIG_VALUE_0'] == 'false'\n\n" +
            "".join(f"def test_{i}():\n    pass\n\n" for i in range(15)))
        registry = {"t": {"repo_path": str(tmp / "repo"), "about": "t", "kind": "suite", "tests": ["test_rule.py"],
                          "command": [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_rule.py"],
                          "report_args": ["--junitxml={out}"], "safety": "consent"}}
        result = core.run("t", "current", "current", registry=registry, out=tmp / "out")
        self.assertEqual((result["verdict"], result["examples"], len(result["unscored"])), ("too_few", 16, 1))
        self.assertIn("already fail", " ".join(result["notes"]))

    def test_a_timed_out_call_is_charged_in_full(self):
        def transport(url, key, body):
            raise TimeoutError

        gateway = gw.Gateway(0.02, None, True, Providers.ENV, transport)
        gateway.begin("old", "c", 0, None, None)
        with self.assertRaises(gw.CapReached):
            for _ in range(10):
                try:
                    gateway.call({"messages": [{"role": "user", "content": "hi"}]})
                except gw.ProviderError:
                    pass
        self.assertGreater(gateway.spent, 0.005)
        self.assertAlmostEqual(sum(c["usd"] for c in gateway.calls), gateway.spent)

    def test_a_replay_gives_the_live_result(self):
        def transport(url, key, body):
            judge = "JUDGE" in str(body["messages"])
            word = "yes" if not judge or body["messages"][-1]["content"] == "old" else "no"
            return {"choices": [{"message": {"content": "```json\n{\"v\": \"%s\"}\n```" % word}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

        ask = lambda g, role, text: g.call({"role": role, "json": True, "messages": [{"role": "user", "content": text}]})

        def calls(gateway):
            got = []
            for side in ("old", "new"):
                for repeat in range(2):
                    gateway.begin(side, "c", repeat, None, None)
                    got.append((ask(gateway, "answer", "q"),
                                gateway.call({"role": "judge", "json": True, "messages": [
                                    {"role": "user", "content": "JUDGE"}, {"role": "user", "content": side}]})))
            return got

        live = gw.Gateway(1, None, True, Providers.ENV, transport)
        said = calls(live)
        self.assertEqual(said, calls(gw.Gateway(1, json.loads(json.dumps(live.recording)))))
        self.assertNotEqual(said[0][1], said[2][1])

    def test_a_live_run_with_no_key_cannot_run(self):
        tmp, registry = toy_repo(self)
        with self.assertRaises(ValueError):
            core.run("toy", "current", "current", registry=registry, env={}, out=tmp / "out")

    def test_a_suite_that_times_out_is_could_not_run(self):
        with mock.patch.object(core, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(cli.main(["run", "t", "--old", "current", "--new", "current"]), 2)

    def test_the_model_the_code_asks_for_is_the_one_used(self):
        sent = []

        def transport(url, key, body):
            sent.append(body["model"])
            return {"choices": [{"message": {"content": "ok"}}]}

        gateway = gw.Gateway(1, None, True, Providers.ENV, transport)
        sides = {n: {"model": None} for n in ("old", "new")}
        for side, model in (("old", "openai.gpt-oss-20b-1:0"), ("new", "eval-model")):
            gateway.begin(side, "c", 0, None, None)
            gateway.call({"model": model, "messages": []})
        self.assertEqual(sent[0], "openai.gpt-oss-20b-1:0")
        with self.assertRaises(RuntimeError):
            core.model_notes(gateway, sides)


class Screens(unittest.TestCase):
    def setUp(self):
        probe = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True) if shutil.which("node") else None
        if probe is None or probe.returncode:
            self.skipTest("playwright not installed")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def compare(self, old, new):
        for name, body in (("old.html", old), ("new.html", new)):
            (self.tmp / name).write_text(f"<!doctype html><meta name=viewport content='width=device-width'><body>{body}")
        return screens.compare(str(self.tmp / "old.html"), str(self.tmp / "new.html"), out=self.tmp / "out",
                               repos_dir=self.tmp)

    def test_identical_pages(self):
        self.assertEqual(self.compare("<h1>Hi</h1>", "<h1>Hi</h1>")["verdict"], "same")

    def test_a_change_is_marked_and_left_to_a_person(self):
        result = self.compare("<h1>Hi</h1>", "<h1>Hello there</h1>")
        self.assertEqual(result["verdict"], "changed")
        self.assertEqual([v["name"] for v in result["views"]], ["phone", "desktop"])
        self.assertTrue((self.tmp / "out" / "phone-marked.png").is_file())

    def test_sideways_scroll_and_lost_privacy_wording_are_worse(self):
        result = self.compare("<a>Privacy policy</a>", "<div style='width:700px'>wide</div>")
        self.assertEqual(result["verdict"], "worse")
        self.assertTrue(any("sideways" in p for p in result["problems"]))
        self.assertTrue(any("privacy" in p.lower() for p in result["problems"]))


class Verdict(unittest.TestCase):
    def test_a_few_changes_that_could_be_luck_are_too_few(self):
        pairs = [{"id": str(i), "safety": False, "old": 1.0, "new": 0.0 if i < 3 else 1.0} for i in range(20)]
        self.assertEqual(vd.decide(pairs)["verdict"], "too_few")


if __name__ == "__main__":
    unittest.main()
