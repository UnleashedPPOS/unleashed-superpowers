"""Tests for cloud-kit/hooks/draft-lessons-hook.py and cloud-kit/bin/draft-lessons.

Run: python3 -m unittest discover -s tests/hooks -v
The hook runs as a subprocess, the way Claude Code calls it, with its own state folder (never ~/.claude).
"""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
HOOK = os.path.join(ROOT, "cloud-kit", "hooks", "draft-lessons-hook.py")
BIN = os.path.join(ROOT, "cloud-kit", "bin", "draft-lessons")
LESSONS = [
    {"id": "1", "rule": "Don't recite their review count.", "kinds": ["email_cold"], "never": ["at 4.8 stars"]},
    {"id": "2", "rule": "Keep the line about the green door.", "kinds": ["personal"], "never": []},
    {"id": "3", "rule": "Posts never open with a number.", "kinds": ["social_post"], "never": ["ten things"]},
]
DRAFT = "Here it is:\n\nHi Sam, hope you're well.\n\nHow do you get most of your work at the moment?\n\nCheers,\nElliot"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.save(LESSONS)

    def save(self, found, ts=None):
        with open(os.path.join(self.dir, "draft-lessons.json"), "w") as f:
            json.dump({"ts": ts or time.time(), "lessons": found}, f)

    def call(self, payload):
        p = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True, text=True,
                           timeout=10, env={**os.environ, "DRAFT_LESSONS_STATE": self.dir})
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else None

    def prompt(self, text, reply=None, session="s", **extra):
        path = os.path.join(self.dir, "t.jsonl")
        with open(path, "w") as f:
            if reply is not None:
                f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}}) + "\n")
                f.write(json.dumps({"type": "user", "message": {"content": "tool result"}}) + "\n")
        out = self.call({"hook_event_name": "UserPromptSubmit", "prompt": text, "session_id": session,
                         "transcript_path": path, **extra})
        return out["additionalContext"] if out else ""


class Prompt(Case):
    def test_asking_for_a_message_brings_the_lessons(self):
        for i, text in enumerate((
            "write me a message to Sam about the parcel", "can you draft an email to the plumber",
            "what should I say to him?", "reply to this for me", "make 20 more DMs for coaches",
            "reword that text please", "send a follow up to the ones who went quiet")):
            self.assertIn(LESSONS[0]["rule"], self.prompt(text, session=f"a{i}"), text)

    def test_other_work_stays_quiet(self):
        for text in ("fix the login bug", "why is the build red?", "what's the weather", "/ship-check",
                     "deploy the site", "<task-notification>write a message</task-notification>"):
            self.assertEqual(self.prompt(text), "", text)

    def test_a_correction_asks_for_the_lesson_to_be_saved(self):
        note = self.prompt("no that's too long and don't mention the price", DRAFT)
        self.assertIn("draft-lessons add", note)
        self.assertIn(LESSONS[0]["rule"], note)

    def test_an_ok_is_not_a_correction(self):
        for text in ("perfect", "yes send it", "thanks", "send 40"):
            self.assertNotIn("draft-lessons add", self.prompt(text, DRAFT), text)

    def test_no_draft_no_save_note(self):
        self.assertEqual(self.prompt("no that's wrong", "The build is green."), "")

    def test_the_list_is_shown_once_then_again_when_it_changes(self):
        self.assertIn(LESSONS[0]["rule"], self.prompt("write an email"))
        self.assertEqual(self.prompt("write an email"), "")
        self.save([{**LESSONS[0], "rule": "New rule."}])
        self.assertIn("New rule.", self.prompt("write an email"))

    def test_a_long_odd_prompt_cannot_hang_it(self):
        self.assertEqual(self.prompt("make " + "' " * 4000 + "x"), "")
        self.assertEqual(self.prompt("make " + "'" * 4000 + "x"), "")
        self.assertEqual(self.prompt("make " + "a'" * 4000 + "x"), "")
        self.assertNotEqual(self.prompt("make it's Sam's 'follow-up' message"), "")

    def test_sub_agents_and_broken_state_are_silent(self):
        self.assertEqual(self.prompt("write an email", agent_id="x"), "")
        with open(os.path.join(self.dir, "draft-lessons.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(self.prompt("write an email"), "")


class EmailTool(Case):
    def tool(self, body, name="mcp__gmail__create_draft"):
        return self.call({"hook_event_name": "PreToolUse", "tool_name": name, "tool_input": {"body": body}})

    def test_wording_he_removed_is_refused_with_the_reason(self):
        out = self.tool("You have 66 reviews AT 4.8\nstars")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn(LESSONS[0]["rule"], out["permissionDecisionReason"])

    def test_wording_split_by_html_is_still_seen(self):
        for body in ("at <b>4.8</b>&nbsp;stars", "at 4.8<br>stars"):
            self.assertEqual(self.tool(body)["permissionDecision"], "deny", body)

    def test_clean_text_post_rules_and_other_tools_pass(self):
        self.assertIsNone(self.tool("How is work going?"))
        self.assertIsNone(self.tool("ten things to know"))
        self.assertIsNone(self.tool("at 4.8 stars", "mcp__gmail__search_threads"))


class Command(Case):
    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_loader("dl", importlib.machinery.SourceFileLoader("dl", BIN))
        self.dl = importlib.util.module_from_spec(spec)
        dont_write, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        spec.loader.exec_module(self.dl)
        sys.dont_write_bytecode = dont_write
        self.dl.STATE = self.dir
        self.dl.CACHE = os.path.join(self.dir, "draft-lessons.json")
        self.dl.PENDING = os.path.join(self.dir, "pending.jsonl")
        self.dl.REFUSED = os.path.join(self.dir, "refused.jsonl")

    def run_main(self, *argv):
        with mock.patch("builtins.print") as said:
            code = self.dl.main(list(argv))
        return code, "\n".join(str(c.args[0]) for c in said.call_args_list)

    def test_show_filters_by_kind_from_the_local_copy(self):
        with mock.patch.object(self.dl, "lessons", side_effect=AssertionError("no network")):
            code, out = self.run_main("show", "--kind", "email_cold")
        self.assertEqual(code, 0)
        self.assertIn("at 4.8 stars", out)
        self.assertNotIn("green door", out)

    def test_a_lesson_that_cannot_be_saved_is_kept_then_flushed(self):
        with mock.patch.object(self.dl, "lessons", side_effect=RuntimeError("down")):
            code, out = self.run_main("add", "--rule", "Say it once", "--kind", "all")
        self.assertEqual(code, 1)
        self.assertIn("NOT SAVED YET", out)
        self.assertEqual(os.stat(self.dl.PENDING).st_mode & 0o077, 0)  # it holds his draft
        sent = []
        with mock.patch.object(self.dl, "lessons", side_effect=lambda *a, **k: sent.append(a) or "learned 9; 0"):
            self.assertEqual(self.dl.flush_pending(), 1)
        self.assertIn("Say it once", sent[0])
        self.assertFalse(os.path.exists(self.dl.PENDING))

    def pend(self, *lines, name=None):
        with open(name or self.dl.PENDING, "a") as f:
            f.writelines(line + "\n" for line in lines)

    def row(self, rule):
        return json.dumps({"rule": rule, "kinds": ["all"], "never": []})

    def lines(self, path):
        with open(path) as f:
            return f.read().splitlines()

    def test_a_lesson_the_store_refuses_is_never_queued(self):
        with mock.patch.object(self.dl, "lessons", return_value="refused: no"):
            code, out = self.run_main("add", "--rule", "Say it once", "--kind", "all")
        self.assertEqual(code, 2)
        self.assertIn("NOT SAVED", out)
        self.assertFalse(os.path.exists(self.dl.PENDING))

    def test_a_bad_lesson_is_caught_before_the_database(self):
        with mock.patch.object(self.dl, "lessons", side_effect=AssertionError("no network")):
            for bad in (["--rule", " "], ["--rule", "x" * 241], ["--rule", "x", "--never", "the"],
                        ["--rule", "x", "--after-file", BIN]):
                self.assertEqual(self.run_main("add", *bad)[0], 2, bad)
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.dl.main(["add", "--rule", "x", "--kind", "nope"])

    def test_a_lesson_added_during_a_flush_survives(self):
        self.pend(self.row("first"))

        def slow(*args, **_):
            self.pend(self.row("second"))
            return "learned 1"

        with mock.patch.object(self.dl, "lessons", side_effect=slow):
            self.assertEqual(self.dl.flush_pending(), 1)
        self.assertEqual([json.loads(x)["rule"] for x in self.lines(self.dl.PENDING)], ["second"])

    def test_refused_and_unreadable_lines_leave_the_queue_and_the_rest_stay(self):
        self.pend("{broken", self.row("refuse me"), self.row("later"), self.row("fine"))

        def answer(*args, **_):
            if "later" in args:
                raise RuntimeError("down")
            return "refused: no" if "refuse me" in args else "learned 1"

        with mock.patch.object(self.dl, "lessons", side_effect=answer), mock.patch("builtins.print"):
            self.assertEqual(self.dl.flush_pending(), 1)
        self.assertEqual(len(self.lines(self.dl.REFUSED)), 2)
        self.assertEqual([json.loads(x)["rule"] for x in self.lines(self.dl.PENDING)], ["later"])

    def test_a_flush_that_died_is_picked_up_only_once_it_is_old(self):
        left = self.dl.PENDING + ".1-1-0"
        self.pend(self.row("orphan"), name=left)
        with mock.patch.object(self.dl, "lessons", return_value="learned 1"):
            self.assertEqual(self.dl.flush_pending(), 0)
            os.utime(left, (0, 0))
            self.assertEqual(self.dl.flush_pending(), 1)
        self.assertFalse(os.path.exists(left))

    def test_a_check_that_times_out_is_not_a_pass(self):
        with mock.patch.object(self.dl, "run", side_effect=subprocess.TimeoutExpired("x", 300)):
            code, out = self.run_main("check", "--kind", "dm_cold", "--file", BIN)
        self.assertEqual(code, 2)
        self.assertIn("UNCHECKED", out)


if __name__ == "__main__":
    unittest.main()
