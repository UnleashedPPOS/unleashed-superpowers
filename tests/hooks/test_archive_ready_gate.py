"""Tests for cloud-kit/hooks/archive-ready-gate.py (PreToolUse on wrap_up).

Run: python3 -m unittest discover -s tests/hooks -v
"""
import importlib.util, io, json, os, subprocess, sys, tempfile, unittest

HOOK = os.path.join(os.path.dirname(__file__), "..", "..", "cloud-kit", "hooks", "archive-ready-gate.py")
spec = importlib.util.spec_from_file_location("archive_ready_gate", HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_use(name, **inp):
    return {"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "tool_use", "id": "t", "name": name, "input": inp}]}}


def tool_result(text):
    return {"type": "user", "message": {"role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t", "content": text}]}}


class Gate(unittest.TestCase):
    def run_gate(self, entries, ask=None, agent=False):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
        self.addCleanup(os.remove, path)
        payload = {"tool_name": "mcp__ccd_turn__wrap_up", "transcript_path": path,
                   "tool_input": {"recap": "x", **({"ask": ask} if ask else {})}}
        if agent:
            payload["agent_id"] = "a1"
        return hook.decide(payload)

    def test_fires_after_code_edit_without_ask(self):
        r = self.run_gate([user("fix the bug"), tool_use("Edit", file_path="/Users/x/Developer/app/a.py")])
        self.assertIn(hook.TAG, r)

    def test_fires_after_merge_command(self):
        self.assertTrue(self.run_gate([user("merge it"), tool_use("Bash", command="gh pr merge 12 --squash")]))

    def test_fires_after_subagent(self):
        self.assertTrue(self.run_gate([user("build it"), tool_use("Agent", prompt="x")]))

    def test_allows_when_wrap_up_asks_founder(self):
        self.assertIsNone(self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py")], ask="Merge it?"))

    def test_allows_read_only_turn(self):
        self.assertIsNone(self.run_gate([user("what is X"), tool_use("Bash", command="git status -sb"),
                                         tool_use("Read", file_path="/Users/x/a.py")]))

    def test_allows_edits_only_in_claude_and_tmp(self):
        self.assertIsNone(self.run_gate([user("note"), tool_use("Write", file_path=os.path.expanduser("~/.claude/x.md")),
                                         tool_use("Write", file_path="/private/tmp/s/x.md")]))

    def test_allows_after_skill_ran(self):
        self.assertIsNone(self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py"),
                                         tool_use("Skill", skill="unleashed-superpowers:archive-ready")]))

    def test_fires_only_once_per_prompt(self):
        self.assertIsNone(self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py"),
                                         tool_result(hook.REASON)]))

    def test_new_prompt_resets(self):
        r = self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py"), tool_result(hook.REASON),
                           user("now also do Y"), tool_use("Edit", file_path="/Users/x/b.py")])
        self.assertTrue(r)

    def test_work_before_last_prompt_does_not_count(self):
        self.assertIsNone(self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py"),
                                         user("thanks, what time is it?")]))

    def test_tool_results_and_reminders_are_not_prompts(self):
        r = self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py"),
                           user("<system-reminder>note</system-reminder>"),
                           user("<task-notification>agent done</task-notification>")])
        self.assertTrue(r)

    def test_skips_subagents(self):
        self.assertIsNone(self.run_gate([user("fix"), tool_use("Edit", file_path="/Users/x/a.py")], agent=True))

    def test_skips_scheduled_runs(self):
        first = user('<scheduled-task name="motor" file="/Users/x/.claude/scheduled-tasks/motor/SKILL.md">go</scheduled-task>')
        self.assertIsNone(self.run_gate([first, tool_use("Edit", file_path="/Users/x/a.py")]))

    def test_prompt_asking_for_check_is_left_to_skill(self):
        self.assertIsNone(self.run_gate([user("/archive-ready"), tool_use("Edit", file_path="/Users/x/a.py")]))

    def test_main_prints_deny_json_and_is_silent_on_garbage(self):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(user("fix")) + "\n" + json.dumps(tool_use("Edit", file_path="/Users/x/a.py")) + "\nnot json\n")
        self.addCleanup(os.remove, path)
        out = subprocess.run([sys.executable, HOOK], input=json.dumps({"transcript_path": path, "tool_input": {}}),
                             capture_output=True, text=True).stdout
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")
        out = subprocess.run([sys.executable, HOOK], input="garbage", capture_output=True, text=True)
        self.assertEqual((out.stdout, out.returncode), ("", 0))


if __name__ == "__main__":
    unittest.main()
