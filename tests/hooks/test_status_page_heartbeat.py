"""Tests for cloud-kit/hooks/status-page-heartbeat.py (keeps the status page live during long work).

Run: python3 -m unittest discover -s tests/hooks -v
"""
import importlib.util, json, os, shutil, tempfile, unittest
from datetime import datetime, timezone
from unittest import mock

HOOK = os.path.join(os.path.dirname(__file__), "..", "..", "cloud-kit", "hooks", "status-page-heartbeat.py")
spec = importlib.util.spec_from_file_location("status_page_heartbeat", HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

T0 = 1_800_000_000.0
URL = "https://claude.ai/artifact/AbC123"
PARENT = "https://claude.ai/artifact/Parent9"


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


def prompt(t, text="do the thing"):
    return {"type": "user", "timestamp": iso(t), "message": {"role": "user", "content": text}}


def tool(t, name, tid="x", **inp):
    return {"type": "assistant", "timestamp": iso(t),
            "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def result(t, text, tid="x"):
    return {"type": "user", "timestamp": iso(t),
            "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def published(t, url=URL, path="/tmp/work-status.html"):
    return [tool(t, "Artifact", tid="pub", file_path=path), result(t, f"Published {path} at {url} (Version 1)", "pub")]


def reason(out):
    return out["hookSpecificOutput"]["permissionDecisionReason"]


def mcp_published(t, name="publish_files", title="My status", url=URL, **inp):
    """A publish through the claude-artifacts tools; the result is JSON text."""
    body = json.dumps({"title": title, "url": url, "version": "1-2"})
    return [tool(t, f"mcp__claude-artifacts__{name}", tid="mcp", **inp), result(t, body, "mcp")]


class HeartbeatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = mock.patch.dict(os.environ, {"HOME": self.tmp})
        self.home.start()
        self.addCleanup(self.home.stop)
        self.path = os.path.join(self.tmp, "t.jsonl")
        open(self.path, "w").close()
        self.repo_file = "/Users/someone/Developer/app/src/x.py"

    def add(self, *entries):
        with open(self.path, "a") as f:
            for e in entries:
                for x in (e if isinstance(e, list) else [e]):
                    f.write(json.dumps(x) + "\n")

    def run_hook(self, now, event="PostToolUse", **extra):
        return hook.main({"transcript_path": self.path, "session_id": "s1", "hook_event_name": event,
                          **({"tool_name": hook.WRAP_UP} if event == "PreToolUse" else {}), **extra}, now=now)

    def test_no_nudge_before_interval(self):
        self.add(prompt(T0), tool(T0 + 60, "Bash", command="ls"))
        self.assertIsNone(self.run_hook(T0 + 29 * 60))

    def test_nudges_after_interval_then_waits_again(self):
        self.add(prompt(T0), published(T0 + 60), tool(T0 + 120, "Edit", file_path=self.repo_file))
        out = self.run_hook(T0 + 60 + 31 * 60)
        msg = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(URL, msg)
        self.assertIn("31 min", msg)
        self.assertIsNone(self.run_hook(T0 + 60 + 45 * 60))  # nudged 14 min ago
        self.assertIsNotNone(self.run_hook(T0 + 60 + 62 * 60))

    def test_publish_resets_the_clock(self):
        self.add(prompt(T0), published(T0 + 25 * 60))
        self.assertIsNone(self.run_hook(T0 + 40 * 60))

    def test_no_page_yet_asks_to_publish_one(self):
        self.add(prompt(T0), tool(T0 + 10, "Edit", file_path=self.repo_file))
        msg = self.run_hook(T0 + 31 * 60)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("No status page yet", msg)

    def test_side_session_uses_parent_page_from_brief(self):
        self.add(prompt(T0, f"Fix the feed. Status page: {PARENT}"), tool(T0 + 10, "Agent", prompt="x"))
        msg = self.run_hook(T0 + 31 * 60)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(PARENT, msg)
        self.assertIn("only this work's lines", msg)

    def test_own_page_beats_brief_link(self):
        self.add(prompt(T0, f"status: {PARENT}"), published(T0 + 60), tool(T0 + 70, "Edit", file_path=self.repo_file))
        msg = self.run_hook(T0 + 40 * 60)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(URL, msg)
        self.assertNotIn(PARENT, msg)

    def test_subagent_calls_ignored(self):
        self.add(prompt(T0))
        self.assertIsNone(self.run_hook(T0 + 90 * 60, agent_id="a1"))

    def test_wrap_up_blocks_once_when_work_after_publish(self):
        self.add(prompt(T0), published(T0 + 60), tool(T0 + 120, "Bash", command="gh pr merge 5 --squash"))
        out = self.run_hook(T0 + 300, event="PreToolUse")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(URL, reason(out))
        self.assertIsNone(self.run_hook(T0 + 400, event="PreToolUse"))

    def test_wrap_up_allows_when_page_published_after_work(self):
        self.add(prompt(T0), tool(T0 + 60, "Edit", file_path=self.repo_file), published(T0 + 120))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_stop_never_blocks(self):
        self.add(prompt(T0), published(T0 + 60), tool(T0 + 120, "Bash", command="gh pr merge 5 --squash"))
        self.assertIsNone(self.run_hook(T0 + 45 * 60, event="Stop"))
        self.assertIsNotNone(self.run_hook(T0 + 46 * 60, event="PreToolUse"))  # and does not use up the gate

    def test_gate_ignores_other_tools(self):
        self.add(prompt(T0), published(T0 + 60), tool(T0 + 120, "Edit", file_path=self.repo_file))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse", tool_name="Bash"))

    def test_claude_artifacts_publish_counts(self):
        for i, (name, inp) in enumerate((("publish_files", {"files": [{"as": "index.html", "path": "/x/job-status.html"}]}),
                                         ("publish_version", {"content": "<!DOCTYPE html>"}),
                                         ("edit_version", {"slug": "u-u-i-d", "edits": []}))):
            t = T0 + i * 1000
            with self.subTest(name):
                self.add(prompt(t), tool(t + 60, "Edit", file_path=self.repo_file), mcp_published(t + 120, name, **inp))
                self.assertIsNone(self.run_hook(t + 45 * 60, event="PreToolUse"))
                self.add(tool(t + 130, "Edit", file_path=self.repo_file))
                self.assertIn(URL, reason(self.run_hook(t + 45 * 60, event="PreToolUse")))

    def test_status_page_and_report_published_together(self):
        name = "mcp__claude-artifacts__publish_files"
        ok = lambda title, url: json.dumps({"title": title, "url": url})
        self.add(prompt(T0), tool(T0 + 60, "Edit", file_path=self.repo_file), tool(T0 + 70, name, tid="a"),
                 tool(T0 + 70, name, tid="b"), result(T0 + 72, ok("My status", URL), "a"),
                 result(T0 + 73, ok("Report", PARENT), "b"))
        self.assertIsNone(self.run_hook(T0 + 45 * 60, event="PreToolUse"))

    def test_edit_made_while_publishing_still_counts(self):
        call, res = mcp_published(T0 + 70)
        self.add(prompt(T0), call, tool(T0 + 71, "Edit", file_path=self.repo_file), res)
        self.assertIn(URL, reason(self.run_hook(T0 + 300, event="PreToolUse")))

    def test_claude_artifacts_edit_of_briefed_page_counts(self):
        self.add(prompt(T0, f"status page: {PARENT}"), tool(T0 + 60, "Edit", file_path=self.repo_file),
                 mcp_published(T0 + 120, "edit_version", title="Open items", url=PARENT, slug="u"))
        self.assertIsNone(self.run_hook(T0 + 45 * 60, event="PreToolUse"))

    def test_claude_artifacts_report_or_failed_publish_does_not_count(self):
        self.add(prompt(T0), tool(T0 + 60, "Edit", file_path=self.repo_file), mcp_published(T0 + 120, title="Report"),
                 tool(T0 + 130, "mcp__claude-artifacts__publish_files", tid="bad", title="My status"),
                 result(T0 + 131, "conflict: base_version is not live", "bad"))
        self.assertIn("No status page yet", reason(self.run_hook(T0 + 45 * 60, event="PreToolUse")))

    def test_wrap_up_ignores_scratch_edits_and_plain_answers(self):
        self.add(prompt(T0), published(T0 + 10), prompt(T0 + 100, "what is X?"),
                 tool(T0 + 110, "Write", file_path="/tmp/scratch.html"), tool(T0 + 120, "Bash", command="git log"))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_wrap_up_short_turn_without_page_is_silent(self):
        self.add(prompt(T0), tool(T0 + 60, "Edit", file_path=self.repo_file))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_wrap_up_long_turn_without_page_asks_for_one(self):
        self.add(prompt(T0), tool(T0 + 60, "Agent", prompt="build it"))
        out = self.run_hook(T0 + 45 * 60, event="PreToolUse")
        self.assertIn("No status page yet", reason(out))

    def test_new_prompt_rearms_gate(self):
        self.add(prompt(T0), published(T0 + 10), tool(T0 + 20, "Bash", command="git commit -m x"))
        self.assertIsNotNone(self.run_hook(T0 + 30, event="PreToolUse"))
        self.add(prompt(T0 + 100), tool(T0 + 120, "Bash", command="git commit -m y"))
        self.assertIsNotNone(self.run_hook(T0 + 130, event="PreToolUse"))

    def test_incremental_reads_and_truncation(self):
        self.add(prompt(T0), published(T0 + 10))
        self.run_hook(T0 + 20)
        open(self.path, "w").close()  # transcript rewritten
        self.add(prompt(T0 + 1000), tool(T0 + 1010, "Edit", file_path=self.repo_file))
        self.assertIn("No status page yet",
                      self.run_hook(T0 + 1000 + 31 * 60)["hookSpecificOutput"]["additionalContext"])

    def test_report_artifact_is_not_the_status_page(self):
        self.add(prompt(T0), published(T0 + 10, url=PARENT, path="/tmp/report.html"),
                 tool(T0 + 20, "Edit", file_path=self.repo_file))
        msg = self.run_hook(T0 + 31 * 60)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(PARENT, msg)
        self.assertIn("No status page yet", msg)

    def test_unrelated_link_in_prompt_is_not_the_page(self):
        self.add(prompt(T0, f"look at this design {PARENT}"), tool(T0 + 10, "Edit", file_path=self.repo_file))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_published_text_in_other_tool_output_ignored(self):
        self.add(prompt(T0), tool(T0 + 10, "Bash", tid="b", command="cat log"),
                 result(T0 + 11, f"Published x at {PARENT}", "b"), tool(T0 + 20, "Edit", file_path=self.repo_file))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_child_session_message_link_is_not_the_page(self):
        msg = f'<cross-session-message from="local_x">Done. Status page: {PARENT}</cross-session-message>'
        self.add(prompt(T0), prompt(T0 + 5, msg), tool(T0 + 10, "Edit", file_path=self.repo_file))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_app_note_about_child_session_page_is_not_the_page(self):
        note = f"<system-reminder>\nThe session X you started ended its turn. Status page: {PARENT}\n</system-reminder>"
        self.add(prompt(T0), prompt(T0 + 5, note), tool(T0 + 10, "Edit", file_path=self.repo_file))
        self.assertIsNone(self.run_hook(T0 + 300, event="PreToolUse"))

    def test_task_notification_does_not_rearm_gate(self):
        self.add(prompt(T0), published(T0 + 10), tool(T0 + 20, "Bash", command="git commit -m x"))
        self.assertIsNotNone(self.run_hook(T0 + 30, event="PreToolUse"))
        self.add(prompt(T0 + 100, "<task-notification>agent done</task-notification>"))
        self.assertIsNone(self.run_hook(T0 + 130, event="PreToolUse"))

    def test_work_after_gate_fires_once(self):
        self.add(prompt(T0), published(T0 + 10), tool(T0 + 20, "Edit", file_path=self.repo_file))
        self.assertIsNotNone(self.run_hook(T0 + 30, event="PreToolUse"))
        self.add(tool(T0 + 40, "Bash", command="gh pr merge 1 --squash"))
        self.assertIsNotNone(self.run_hook(T0 + 50, event="PreToolUse"))
        self.assertIsNone(self.run_hook(T0 + 60, event="PreToolUse"))

    def test_read_only_long_turn_no_nudge(self):
        self.add(prompt(T0), tool(T0 + 10, "Bash", command="ls"))
        self.assertIsNone(self.run_hook(T0 + 90 * 60))

    def test_cloud_fallback_in_gate_reason(self):
        self.add(prompt(T0), tool(T0 + 60, "Agent", prompt="build it"))
        self.assertIn("PR description", reason(self.run_hook(T0 + 45 * 60, event="PreToolUse")))

    def test_bad_input_is_silent(self):
        self.assertIsNone(hook.main({"transcript_path": "/nope"}))

    # --- hardening: bad env, bad state, huge transcripts, odd ids ---
    def test_bad_interval_env_falls_back(self):
        for raw, want in (("abc", 1800), ("nan", 1800), ("0", 60), ("-5", 60), ("inf", 1800), ("10", 600)):
            with mock.patch.dict(os.environ, {"STATUS_HEARTBEAT_MIN": raw}):
                self.assertEqual(hook.interval(), want, raw)

    def test_wrong_typed_state_is_reset_not_fatal(self):
        state_dir, base = hook.state_base({"session_id": "s1"})
        for bad in ({"off": "x"}, {"off": -5}, {"work": "yes"}, {"url": 3}, [], {"off": True}):
            with open(base + ".json", "w") as f:
                json.dump(bad, f)
            self.add(prompt(T0), tool(T0 + 60, "Edit", file_path=self.repo_file))
            out = self.run_hook(T0 + 31 * 60)
            self.assertIn("[status-page]", out["hookSpecificOutput"]["additionalContext"], bad)

    def test_huge_transcript_without_state_reads_the_tail_only(self):
        with mock.patch.object(hook, "MAX_READ", 4096):
            self.add(*[tool(T0, "Read", file_path="/x") for _ in range(200)])
            self.add(prompt(T0 + 1), tool(T0 + 60, "Edit", file_path=self.repo_file))
            out = self.run_hook(T0 + 31 * 60)
        self.assertIsNotNone(out)

    def test_line_longer_than_read_window_does_not_stall(self):
        with mock.patch.object(hook, "MAX_READ", 1024):
            with open(self.path, "a") as f:
                f.write("x" * 5000 + "\n")
            for _ in range(8):
                self.run_hook(T0)
            self.add(prompt(T0 + 1), tool(T0 + 60, "Edit", file_path=self.repo_file))
            out = self.run_hook(T0 + 31 * 60)
        self.assertIsNotNone(out)

    def test_odd_session_ids_stay_inside_state_dir(self):
        for sid in ("../../evil", 12345, "", None, "/"):
            state_dir, base = hook.state_base({"session_id": sid})
            self.assertEqual(os.path.dirname(base), state_dir, sid)

    def test_non_dict_tool_input_does_not_skip_later_blocks(self):
        bad = {"type": "assistant", "timestamp": iso(T0 + 60), "message": {"content": [
            {"type": "tool_use", "id": "a", "name": "Edit", "input": "oops"},
            {"type": "tool_use", "id": "b", "name": "Edit", "input": {"file_path": self.repo_file}}]}}
        self.add(prompt(T0), bad)
        self.assertIsNotNone(self.run_hook(T0 + 31 * 60))


if __name__ == "__main__":
    unittest.main()
