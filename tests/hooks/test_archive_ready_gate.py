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


def tool_use(name, id="t", **inp):
    return {"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "tool_use", "id": id, "name": name, "input": inp}]}}


def tool_result(text, id="t", is_error=False):
    return {"type": "user", "message": {"role": "user",
            "content": [{"type": "tool_result", "tool_use_id": id, "content": text, "is_error": is_error}]}}


def denied_wrap_up():
    return [tool_use("mcp__ccd_turn__wrap_up", id="w1", recap="x"),
            tool_result([{"type": "text", "text": hook.REASON}], id="w1", is_error=True)]


EDIT = tool_use("Edit", file_path="/Users/x/Developer/app/a.py")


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
        self.assertIsNone(self.run_gate([user("fix"), EDIT, *denied_wrap_up()]))

    def test_tag_in_other_tool_output_does_not_suppress(self):
        self.assertTrue(self.run_gate([user("fix"), EDIT, tool_use("Bash", id="b", command="cat hook.py"),
                                       tool_result(hook.REASON, id="b")]))

    def test_new_prompt_resets(self):
        r = self.run_gate([user("fix"), EDIT, *denied_wrap_up(),
                           user("now also do Y"), tool_use("Edit", file_path="/Users/x/b.py")])
        self.assertTrue(r)

    def test_change_commands(self):
        for cmd in ["git commit -m x", "git -C /r push -u origin b", "cd r && git merge main",
                    "supabase db push", "gh pr merge 3 --squash", "gh pr ready 3", "git rebase origin/main"]:
            with self.subTest(cmd=cmd):
                self.assertTrue(self.run_gate([user("go"), tool_use("Bash", command=cmd)]))

    def test_read_only_git_commands(self):
        for cmd in ["git merge-base origin/main HEAD", "git log --merges", "git status -sb",
                    "git log --grep=commit", "git --no-pager log -1", "git show HEAD --stat"]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.run_gate([user("look"), tool_use("Bash", command=cmd)]))

    def test_ctx_execute_merge_counts(self):
        self.assertTrue(self.run_gate([user("merge"), tool_use("mcp__plugin_context-mode_context-mode__ctx_execute",
                                                                language="shell", code="gh pr merge 9 --squash")]))
        self.assertTrue(self.run_gate([user("merge"), tool_use("mcp__plugin_context-mode_context-mode__ctx_batch_execute",
                                                                commands=[{"label": "m", "command": "git push"}])]))

    def test_multiedit_and_notebook_count(self):
        self.assertTrue(self.run_gate([user("x"), tool_use("MultiEdit", file_path="/Users/x/a.py")]))
        self.assertTrue(self.run_gate([user("x"), tool_use("NotebookEdit", notebook_path="/Users/x/a.ipynb")]))

    def test_reminder_mentioning_skill_does_not_skip(self):
        r = self.run_gate([user("<system-reminder>skills: archive-ready ...</system-reminder>build the archive-ready skill"), EDIT])
        self.assertTrue(r)

    def test_cross_session_and_auto_continuation_are_not_prompts(self):
        xs = {"type": "user", "turnOrigin": "sdk", "message": {"content": '<cross-session-message from="local_1">hi</cross-session-message>'}}
        ac = {"type": "user", "turnOrigin": "auto_continuation", "message": {"content": "The app was quit while you were working"}}
        self.assertIsNone(self.run_gate([user("fix"), EDIT, *denied_wrap_up(), xs, ac]))

    def test_image_only_founder_message_is_a_prompt(self):
        img = {"type": "user", "origin": {"kind": "human"}, "message": {"content": [{"type": "image"}]}}
        self.assertTrue(self.run_gate([user("fix"), EDIT, *denied_wrap_up(), img, EDIT]))

    def test_reads_big_transcript_backwards(self):
        big = [tool_result("x" * 5000, id=f"r{i}") for i in range(600)]  # ~3 MB, several chunks
        self.assertTrue(self.run_gate([user("old"), *big, user("fix"), *big, EDIT]))
        self.assertIsNone(self.run_gate([user("old"), EDIT, *big, user("thanks")]))

    def test_missing_or_promptless_transcript_allows(self):
        self.assertIsNone(hook.decide({"transcript_path": "/nonexistent.jsonl", "tool_input": {}}))
        self.assertIsNone(self.run_gate([tool_use("Edit", file_path="/Users/x/a.py")]))

    def test_side_session_brief_counts_as_prompt(self):
        brief = {"type": "user", "turnOrigin": "peer", "message": {"content": "Build the thing in repo X"}}
        self.assertTrue(self.run_gate([brief, EDIT]))
        self.assertIsNone(self.run_gate([brief, EDIT, *denied_wrap_up()]))

    def test_quoted_scheduled_path_is_not_a_scheduled_run(self):
        self.assertTrue(self.run_gate([user("why did ~/.claude/scheduled-tasks/motor/SKILL.md fail? fix it"), EDIT]))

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

    def test_slash_command_counts_as_run(self):
        cmd = user("<command-message>archive-ready</command-message>\n<command-name>/unleashed-superpowers:archive-ready</command-name>")
        self.assertIsNone(self.run_gate([user("fix"), EDIT, cmd]))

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
