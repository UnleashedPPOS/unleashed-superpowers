"""Tests for cloud-kit/hooks/cloud-launch.py (cloud jobs really start, and none sits frozen).

Run: python3 -m unittest discover -s tests/hooks -v
Payload shapes are copied from real RemoteTrigger results (2026-12-22 to 2026-12-29).
"""
import json, os, subprocess, sys, tempfile, time, unittest
from datetime import datetime, timezone

HOOK = os.path.join(os.path.dirname(__file__), "..", "..", "cloud-kit", "hooks", "cloud-launch.py")
PROMPT = ("[2026-12-22T22:25:46.299602Z] permission prompt Bash: [correction-check] This call repeats a mistake "
          "- risky-git-ask: Destructive git operation (found: git reset -q --hard)")
INIT = "[2026-12-22T22:20:00.1Z] init: model=claude-sonnet-5-6 cwd=/home/user"
TOOL = '[2026-12-22T22:20:05.1Z] tool_use Bash: {"command":"ls"}'


def iso(offset=0):
    return datetime.fromtimestamp(time.time() + offset, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.123456Z")


class CloudLaunch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "s", "cloud-runs.json")

    def hook(self, payload, args=()):
        p = subprocess.run([sys.executable, HOOK, *args], input=json.dumps(payload), capture_output=True, text=True,
                           env={**os.environ, "CLOUD_RUNS_STATE": self.path}, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "")
        return p.stdout.strip()

    def call(self, action, result, chat="c1", status=200, summary="", text=False, **inp):
        resp = {"status": status, "json": json.dumps(result), "summary": summary}
        if text:
            resp = f"HTTP {status}\n{json.dumps(result)}\n\n{summary}"
        return self.hook({"hook_event_name": "PostToolUse", "tool_name": "RemoteTrigger", "session_id": chat,
                   "tool_input": {"action": action, **inp}, "tool_response": resp})

    def wrap(self, chat="c1", **extra):
        out = self.hook({"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__wrap_up",
                         "session_id": chat, "tool_input": {"recap": "x"}, **extra})
        if not out:
            return None
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "deny")
        return d["permissionDecisionReason"]

    def job(self, tid="trig_1"):
        with open(self.path) as f:
            return json.load(f)[tid]

    def age(self, seconds, tid="trig_1"):
        with open(self.path) as f:
            jobs = json.load(f)
        for k in ("due", "seen"):
            jobs[tid][k] -= seconds
        with open(self.path, "w") as f:
            json.dump(jobs, f)

    def launch(self, **kw):
        trig = {"id": "trig_1", "name": "build x", "cron_expression": "", "run_once_at": iso(86400), "enabled": True}
        self.call("create", {"trigger": trig}, **kw)
        self.call("run", {"session_id": "cse_1", "trigger": trig}, trigger_id="trig_1", **kw)

    def log(self, *lines, **kw):
        self.call("get_run_log", {"session_id": "cse_1", "next_cursor": None}, summary="(content)\n" + "\n".join(lines),
                  session_id="cse_1", **kw)

    # --- the gate ---
    def test_unseen_job_blocks_wrap_up_once(self):
        self.launch()
        self.age(600)
        self.assertIn("trig_1", self.wrap())
        self.assertIsNone(self.wrap())

    def test_just_launched_gets_time_to_start(self):
        self.launch()
        self.assertIsNone(self.wrap())

    def test_seen_working_passes(self):
        self.launch()
        self.log(INIT, TOOL)
        self.age(600)
        self.assertEqual(self.job()["state"], "working")
        self.assertIsNone(self.wrap())

    def test_printed_text_result_is_read_too(self):
        self.launch(text=True)
        self.log(INIT, TOOL, text=True)
        self.assertEqual(self.job()["state"], "working")

    def test_waiting_for_approval_is_stuck(self):
        self.launch()
        self.log(INIT, TOOL, PROMPT)
        self.age(600)
        self.assertIn("approval", self.wrap())

    def test_answered_prompt_is_not_stuck(self):
        self.launch()
        self.log(INIT, PROMPT, TOOL)
        self.assertEqual(self.job()["state"], "working")

    def test_too_many_tasks_is_a_failed_start(self):
        self.launch()
        self.log("[2026-12-24T19:18:25.6Z] env[error]: Too many tasks at once. Try again in a few minutes.")
        self.assertEqual(self.job()["state"], "failed")

    def test_only_allocating_is_not_started(self):
        self.launch()
        self.log("[2026-12-24T19:27:07.8Z] env[info]: Allocating sandbox")
        self.age(600)
        self.assertIn("fired", self.wrap())

    def test_new_trouble_is_raised_again(self):
        self.launch()
        self.age(600)
        self.assertTrue(self.wrap())
        self.log(INIT, PROMPT)
        self.assertIn("stuck", self.wrap())

    def test_other_chats_jobs_and_sub_agents_are_left_alone(self):
        self.launch(chat="other")
        self.age(600)
        self.assertIsNone(self.wrap())
        self.assertIsNone(self.wrap(chat="other", agent_id="a1"))
        self.assertTrue(self.wrap(chat="other"))

    # --- what each call teaches the ledger ---
    def test_booked_for_later_is_quiet_until_due(self):
        self.call("create", {"trigger": {"id": "trig_1", "name": "b", "run_once_at": iso(3600)}})
        self.assertIsNone(self.wrap())
        self.age(7200)
        self.assertIn("booked", self.wrap())

    def test_recurring_routine_not_tracked(self):
        self.call("create", {"trigger": {"id": "trig_1", "cron_expression": "0 6 * * *", "next_run_at": iso(-600)}})
        self.assertIsNone(self.wrap())

    def test_get_reads_the_last_run(self):
        self.launch()
        run = {"session_id": "cse_1", "fired_at": iso(), "status": "ROUTINE_RUN_STATUS_FAILED",
               "failure_reason": "ROUTINE_RUN_FAILURE_REASON_USAGE_LIMIT_REACHED"}
        self.call("get", {"trigger": {"id": "trig_1", "last_run": run}}, trigger_id="trig_1")
        self.assertEqual((self.job()["state"], self.job()["note"]), ("failed", "USAGE_LIMIT_REACHED"))
        run["status"] = "ROUTINE_RUN_STATUS_SUCCEEDED"
        self.call("get", {"trigger": {"id": "trig_1", "last_run": run}}, trigger_id="trig_1")
        self.assertEqual(self.job()["state"], "finished")

    def test_pending_get_does_not_hide_a_stuck_run(self):
        self.launch()
        self.log(INIT, PROMPT)
        run = {"session_id": "cse_1", "fired_at": iso(), "status": "ROUTINE_RUN_STATUS_PENDING"}
        self.call("get", {"trigger": {"id": "trig_1", "last_run": run}}, trigger_id="trig_1")
        self.assertEqual(self.job()["state"], "stuck")

    def test_list_runs_states(self):
        self.launch()
        row = {"id": "cse_1", "worker_status": "running"}
        self.call("list_runs", {"data": [row]}, trigger_id="trig_1")
        self.assertEqual(self.job()["state"], "working")
        row["worker_status"] = "requires_action"
        self.call("list_runs", {"data": [row]}, trigger_id="trig_1")
        self.assertEqual(self.job()["state"], "stuck")

    def test_switching_off_after_run_keeps_watching_and_before_run_cancels(self):
        self.launch()
        self.call("update", {"trigger": {"id": "trig_1", "enabled": False}}, trigger_id="trig_1")
        self.assertEqual(self.job()["state"], "fired")
        self.call("create", {"trigger": {"id": "trig_2", "run_once_at": iso(60)}})
        self.call("update", {"trigger": {"id": "trig_2", "enabled": False}}, trigger_id="trig_2")
        self.assertEqual(self.job("trig_2")["state"], "cancelled")

    def test_run_with_a_live_booking_says_to_switch_it_off(self):
        """12 one-off jobs ran twice because the booking stayed on after `run`."""
        trig = {"id": "trig_1", "run_once_at": iso(9999), "next_run_at": iso(9999), "enabled": True}
        out = self.call("run", {"session_id": "cse_1", "trigger": trig}, trigger_id="trig_1")
        self.assertIn("enabled:false", json.loads(out)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.call("run", {"session_id": "cse_1", "trigger": {**trig, "enabled": False}}, trigger_id="trig_1"), "")

    def test_rebooked_job_is_watched_again(self):
        self.launch()
        self.log(INIT, "[2026-12-22T22:30:00Z] result: success is_error=false")
        self.assertEqual(self.job()["state"], "finished")
        run = {"session_id": "cse_1", "fired_at": iso(), "status": "ROUTINE_RUN_STATUS_SUCCEEDED"}
        when = iso(3600)
        self.call("update", {"trigger": {"id": "trig_1", "enabled": True, "run_once_at": when, "last_run": run}},
                  chat="c2", trigger_id="trig_1", body={"run_once_at": when})
        self.assertEqual((self.job()["state"], self.job()["chat"]), ("booked", "c2"))
        self.age(7200)
        self.assertIn("booked", self.wrap(chat="c2"))

    def test_abandoned_run_is_a_failure(self):
        self.launch()
        self.log(INIT, TOOL)
        run = {"session_id": "cse_1", "fired_at": iso(), "status": "ROUTINE_RUN_STATUS_ABANDONED"}
        self.call("get", {"trigger": {"id": "trig_1", "last_run": run}}, trigger_id="trig_1")
        self.assertEqual((self.job()["state"], self.job()["note"]), ("failed", "ABANDONED"))

    def test_old_run_in_get_does_not_hide_a_rerun(self):
        self.launch()
        self.age(600)
        self.call("run", {"session_id": "cse_2", "trigger": {"id": "trig_1"}}, trigger_id="trig_1")
        run = {"session_id": "cse_1", "fired_at": iso(-600), "status": "ROUTINE_RUN_STATUS_SUCCEEDED"}
        self.call("get", {"trigger": {"id": "trig_1", "last_run": run}}, trigger_id="trig_1")
        self.assertEqual((self.job()["state"], self.job()["run"]), ("fired", "cse_2"))

    def test_two_live_runs_of_one_trigger_are_both_watched(self):
        self.launch()
        self.log(INIT, TOOL)
        self.call("run", {"session_id": "cse_2", "trigger": {"id": "trig_1"}}, trigger_id="trig_1")
        self.log(INIT, PROMPT)
        self.assertEqual(self.job("trig_1 cse_1")["state"], "stuck")
        self.assertEqual(self.job()["state"], "fired")

    def test_idle_run_in_the_list_keeps_what_the_log_showed(self):
        self.launch()
        self.log(INIT, TOOL)
        self.call("list_runs", {"data": [{"id": "cse_1", "worker_status": "idle"}]}, trigger_id="trig_1")
        self.assertEqual(self.job()["state"], "working")

    def test_refused_call_records_nothing(self):
        self.call("create", {"error": "x"}, status=429)
        self.assertFalse(os.path.exists(self.path) and json.load(open(self.path)))

    def test_older_log_page_ignored(self):
        self.launch()
        self.log(INIT, PROMPT)
        self.log(INIT, TOOL, cursor="abc")
        self.assertEqual(self.job()["state"], "stuck")

    # --- the sweep ---
    def test_open_lists_trouble_and_long_unseen_work(self):
        self.launch()
        self.log(INIT, TOOL)
        self.assertEqual(self.hook({}, ["--open"]), "none")
        self.age(3600)
        self.assertIn("trig_1 | working", self.hook({}, ["--open"]))

    def test_garbage_never_breaks(self):
        for resp in (None, "", "HTTP 500 oops", {"status": 200, "json": "nope"}, [], 7):
            self.hook({"hook_event_name": "PostToolUse", "tool_name": "RemoteTrigger",
                       "tool_input": {"action": "run"}, "tool_response": resp})


if __name__ == "__main__":
    unittest.main()
