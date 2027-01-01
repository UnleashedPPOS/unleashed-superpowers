"""Tests for cloud-kit/hooks/correction-checks.py and corrections_lib.py.

Every check in corrections.json carries bad examples (must fire) and good examples (must stay quiet);
this file runs all of them, then tests the four hook events end to end. Credential examples are
written as {{fake:<kind>}} and expanded at runtime, so no secret-shaped string is committed.
"""
import importlib.machinery, importlib.util, io, json, os, re, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOKS = os.path.join(ROOT, "cloud-kit", "hooks")
sys.path.insert(0, HOOKS)
import corrections_lib as lib  # noqa: E402

spec = importlib.util.spec_from_file_location("correction_checks", os.path.join(HOOKS, "correction-checks.py"))
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

REG = lib.load()
OWN = [e for e in REG if e["class"] == "check" and not e["check"].startswith("external:")]


def run_example(entry, ex):
    ex = {"text": ex} if isinstance(ex, str) else ex
    text = lib.expand_fakes(ex["text"])
    ctx = dict(ex.get("ctx") or {})
    hits = []
    for surface in lib.surfaces(entry):
        if (surface == "write") != ("path" in ex):
            continue
        if "path" in ex:
            ctx["path"] = ex["path"]
        hits += lib.evaluate(surface, text, ctx, registry=[entry])
    return hits


class TempHome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class ExamplesTest(TempHome):
    def test_every_own_check_has_examples(self):
        for e in OWN:
            with self.subTest(e["id"]):
                self.assertTrue(e.get("bad"), "needs a bad example")
                self.assertTrue(e.get("good"), "needs a good example")
                self.assertIn(e["action"], ("block", "ask", "warn", "context"))
                self.assertTrue(e.get("message"))

    def test_bad_examples_fire(self):
        for e in OWN:
            for ex in e["bad"]:
                with self.subTest(id=e["id"], ex=ex):
                    self.assertTrue(run_example(e, ex), "should fire")

    def test_good_examples_stay_quiet(self):
        for e in OWN:
            for ex in e["good"]:
                with self.subTest(id=e["id"], ex=ex):
                    self.assertEqual(run_example(e, ex), [], "should stay quiet")

    def test_regex_checks_compile(self):
        for e in OWN:
            if e["check"] == "regex":
                lib._rx(e)
            else:
                self.assertIn(e["check"][3:], lib.FUNCTIONS)

    def test_brief_minimum_checks_exist(self):
        ids = {e["id"] for e in OWN}
        for need in ("unverified-url-in-reply", "openrouter-outside-os", "brand-x-for-y-copy",
                     "time-estimate-in-reply", "secret-pasted-in-prompt", "secret-in-tool-input", "status-in-chat"):
            self.assertIn(need, ids)


class NoRepliesClaimTest(TempHome):
    """A claim that nobody replied needs a fresh `replies` run (founder told wrong on 2026-11-25)."""
    def fires(self, text="No sales replies yet."):
        entry = next(e for e in REG if e["id"] == "no-replies-claim-unchecked")
        return bool(lib.evaluate("reply", text, {}, registry=[entry]))

    def stamp(self, body):
        path = os.path.expanduser(lib.REPLIES_STAMP)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(body)

    def test_fires_until_the_inbox_was_really_checked(self):
        self.assertTrue(self.fires())
        self.stamp(json.dumps({"ts": time.time(), "unconfirmed": []}))
        self.assertFalse(self.fires())

    def test_a_channel_that_was_not_read_must_be_owned_up_to(self):
        self.stamp(json.dumps({"ts": time.time(), "unconfirmed": ["whatsapp_business", "instagram"]}))
        for text in ("No replies yet.", "No WhatsApp replies yet.", "Nobody has replied on Instagram."):
            with self.subTest(text):
                self.assertTrue(self.fires(text))
        for text in ("No email replies yet.", "No replies yet, but WhatsApp could not be checked."):
            with self.subTest(text):
                self.assertFalse(self.fires(text))

    def test_message_points_at_a_command_that_exists(self):
        entry = next(e for e in REG if e["id"] == "no-replies-claim-unchecked")
        said = lib.describe([(entry, "x")])  # a fresh home has no ~/.claude/bin
        path = re.search(r"`([^`]*replies)`", said).group(1)
        self.assertTrue(os.access(path, os.X_OK), path)

    def test_old_future_or_corrupt_stamp_does_not_count(self):
        for body in (json.dumps({"ts": time.time() - lib.REPLIES_FRESH - 5, "unconfirmed": []}),
                     json.dumps({"ts": time.time() + 999, "unconfirmed": []}), json.dumps({"ts": time.time()}), "{", "[]"):
            with self.subTest(body):
                self.stamp(body)
                self.assertTrue(self.fires())


class RepliesCommandTest(TempHome):
    @classmethod
    def setUpClass(cls):
        loader = importlib.machinery.SourceFileLoader("replies_cmd", os.path.join(ROOT, "cloud-kit", "bin", "replies"))
        cls.cmd = importlib.util.module_from_spec(importlib.util.spec_from_loader("replies_cmd", loader))
        loader.exec_module(cls.cmd)

    def run_with(self, **kw):
        out = io.StringIO()
        with mock.patch.object(self.cmd, "read_inbox", **kw), redirect_stdout(out):
            code = self.cmd.main([])
        return code, out.getvalue(), os.path.exists(os.path.expanduser(self.cmd.STAMP))

    def test_failure_says_could_not_check_and_leaves_no_stamp(self):
        code, out, stamped = self.run_with(side_effect=RuntimeError("down"))
        self.assertEqual((code, stamped), (1, False))
        self.assertIn("COULD NOT CHECK", out)

    def test_success_names_people_and_unread_channels_and_stamps(self):
        data = {"wrote": [{"channel": "whatsapp_business", "people": 2}],
                "waiting": [{"channel": "whatsapp_business", "tier": 1, "since": "2026-11-25", "who": "Acme", "said": "how much?"},
                            {"channel": "email", "tier": 4, "since": "2026-11-25", "who": "Bee", "said": "no thanks"}],
                "other": {"opted_out": 1, "automatic": 0, "snoozed": 0},
                "blind": [{"channel": "instagram", "state": "not_logged_in", "last_ok": None}]}
        code, out, stamped = self.run_with(return_value=data)
        self.assertEqual((code, stamped), (0, True))
        self.assertIn("asked the price | Acme", out)
        self.assertNotIn("Bee", out)
        self.assertIn("instagram (last read never)", out)
        self.assertIn("Also: 1 asked to stop", out)
        self.assertEqual(lib.replies_stamp(), ["instagram"])

    def test_empty_window_is_refused(self):
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            self.cmd.main(["--days", "0"])

    def test_database_password_never_reaches_a_command_line(self):
        with mock.patch.dict(os.environ, {"SUPABASE_DB_URL": "postgresql://u:p%40ss@h:6543/db"}), \
                mock.patch.object(self.cmd.subprocess, "run") as run:
            self.cmd.run_psql("/x.sql", 30)
        self.assertNotIn("ss", " ".join(run.call_args[0][0]).replace("/x.sql", ""))
        self.assertEqual(run.call_args[1]["env"]["PGPASSWORD"], "p@ss")
        self.assertNotIn("SUPABASE_DB_URL", run.call_args[1]["env"])

    def test_stamp_path_is_the_one_the_check_reads(self):
        self.assertEqual(self.cmd.STAMP, lib.REPLIES_STAMP)


class EngineTest(TempHome):
    def test_override_skips_one_check(self):
        e = next(x for x in OWN if x["id"] == "empty-commit-ci-restart")
        self.assertTrue(lib.evaluate("bash", "git commit --allow-empty -m x", {}, registry=[e]))
        self.assertFalse(lib.evaluate("bash", "git commit --allow-empty -m x  # correction-ok: empty-commit-ci-restart",
                                      {}, registry=[e]))

    def test_safety_checks_cannot_be_overridden(self):
        safety = {"secret-in-tool-input", "print-secret", "openrouter-outside-os", "test-account-delete",
                  "never-fable-subagent"}
        for e in OWN:
            if e["id"] in safety:
                self.assertTrue(e.get("no_override"), e["id"])
        e = next(x for x in OWN if x["id"] == "test-account-delete")
        bad = lib.expand_fakes(e["bad"][0]) if isinstance(e["bad"], list) else e["bad"]
        self.assertTrue(lib.evaluate(e["surface"][0] if isinstance(e["surface"], list) else e["surface"],
                                     bad + "\n# correction-ok: test-account-delete", {}, registry=[e]))

    def test_deferral_catches_time_excuses(self):
        e = next(x for x in OWN if x["id"] == "deferral-in-reply")
        for text in ("Given time constraints, I skipped the docs.", "I scoped it down to the API only.",
                     "Due to time limits the tests are partial."):
            self.assertTrue(lib.evaluate("reply", text, {}, registry=[e]), text)

    def test_reply_checks_are_linear_on_long_unpunctuated_text(self):
        import time
        for text in ("x" * 200000, "word " * 40000, "\n" * 50000, " " * 300000):
            t = time.time()
            lib.evaluate("reply", text, {"page_published": True, "seen_urls": set()})
            self.assertLess(time.time() - t, 2.0, repr(text[:10]))

    def test_multi_question_still_counts(self):
        e = next(x for x in OWN if x["id"] == "multiple-questions-in-reply")
        self.assertTrue(lib.evaluate("reply", "Should I use A? Or should I use B?", {}, registry=[e]))
        self.assertFalse(lib.evaluate("reply", "Done. Want B too?", {}, registry=[e]))

    def test_time_estimate_false_positives(self):
        e = next(x for x in OWN if x["id"] == "time-estimate-in-reply")
        for text in ("The eta field is null.", "That is a quick win.", "It is ~10 minutes slower than before."):
            self.assertFalse(lib.evaluate("reply", text, {}, registry=[e]), text)

    def test_secret_detail_never_echoes_value(self):
        key = lib.expand_fakes("{{fake:anthropic}}")
        hits = lib.evaluate("reply", f"key: {key}", {})
        self.assertTrue(hits)
        self.assertNotIn(key, lib.describe(hits))

    def test_anon_jwt_is_not_a_secret(self):
        self.assertEqual(lib.find_secrets(lib.expand_fakes("{{fake:anon-jwt}}")), [])
        self.assertEqual(lib.find_secrets(lib.expand_fakes("{{fake:service-jwt}}")), ["Supabase service-role JWT"])

    def test_broken_check_is_skipped(self):
        broken = {"id": "x", "class": "check", "surface": "bash", "action": "block", "check": "fn:missing", "message": "m"}
        self.assertEqual(lib.evaluate("bash", "anything", {}, registry=[broken]), [])

    def test_registry_files_are_never_checked(self):
        text = lib.expand_fakes("x = '{{fake:openrouter}}'")
        self.assertEqual(lib.evaluate("write", text, {"path": "/r/cloud-kit/hooks/corrections.json"}), [])
        self.assertTrue(lib.evaluate("write", text, {"path": "/r/src/llm.ts"}))

    def test_hits_logged_without_text(self):
        hits = lib.evaluate("bash", "git commit --allow-empty -m retrigger", {})
        lib.log_hits(hits, "bash")
        with open(os.path.join(self.tmp.name, ".claude", "state", "corrections-hits.jsonl")) as f:
            log = f.read()
        row = json.loads(log.splitlines()[0])
        self.assertEqual(row["id"], "empty-commit-ci-restart")
        self.assertNotIn("retrigger", log)

    def test_code_in_reply_is_ignored(self):
        self.assertEqual(lib.evaluate("reply", "Starter:\n```\nThis will take about 2 hours\n```", {}), [])


def write_transcript(path, entries):
    with open(path, "w") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")


def prompt(text, uuid="p1"):
    return {"type": "user", "uuid": uuid, "message": {"role": "user", "content": text}}


def tool_call(mid, tid, name, inp, text=None):
    content = ([{"type": "text", "text": text}] if text else []) + [{"type": "tool_use", "id": tid, "name": name, "input": inp}]
    return {"type": "assistant", "uuid": mid + tid, "message": {"id": mid, "role": "assistant", "content": content}}


def result(tid, text):
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def reply(text, mid="mfinal"):
    return {"type": "assistant", "uuid": mid, "message": {"id": mid, "role": "assistant", "content": [{"type": "text", "text": text}]}}


class EventTest(TempHome):
    def call(self, payload):
        buf = io.StringIO()
        with redirect_stdout(buf), mock.patch("sys.stdin", io.StringIO(json.dumps(payload))):
            out = hook.main(json.load(sys.stdin))
        return out

    def transcript(self, entries):
        p = os.path.join(self.tmp.name, "t.jsonl")
        write_transcript(p, entries)
        return p

    # PreToolUse
    def test_pre_tool_blocks(self):
        out = self.call({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                         "tool_input": {"command": "git commit --allow-empty -m 'ci: kick'"}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("empty-commit-ci-restart", out["hookSpecificOutput"]["permissionDecisionReason"])

    @mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": ""})  # a cloud run denies instead of asking
    def test_pre_tool_asks(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": ""}):
            out = self.call({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                             "tool_input": {"command": "git push --force origin main"}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")

    def cloud(self, command):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            return self.call({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}})

    def test_cloud_never_asks(self):
        """Seven cloud runs froze on this question in December 2026: nobody can answer it there."""
        for cmd in ("git reset -q --hard origin/main", "git branch -D x", "git push -q -f origin x",
                    "git reset --hard  # correction-ok: risky-git-ask"):
            out = self.cloud(cmd)["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny", cmd)
            self.assertIn("git switch -c", out["permissionDecisionReason"])
            self.assertNotIn("correction-ok", out["permissionDecisionReason"])

    def test_cloud_allows_the_safe_ways_it_names(self):
        for cmd in ("git fetch origin && git switch -c fix/x origin/main", "git branch -d x",
                    "git push --force-with-lease origin x"):
            self.assertIsNone(self.cloud(cmd), cmd)

    def test_every_ask_check_has_a_cloud_way_round(self):
        for e in REG:
            if e.get("action") == "ask":
                self.assertTrue(e.get("cloud"), e["id"])

    def test_pre_tool_read_and_grep_of_secret_files(self):
        def call(tool, **inp):
            return self.call({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp})
        for out in (call("Read", file_path="/app/.env"), call("Grep", pattern="KEY", path="/app/.env", output_mode="content"),
                    call("Grep", pattern="KEY", glob=".env*", output_mode="content")):
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("print-secret", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertFalse(call("Read", file_path="/app/.env.example"))
        self.assertFalse(call("Grep", pattern="KEY", path="/app/.env"))  # file names only
        self.assertFalse(call("Grep", pattern="process.env", path="/app/src", output_mode="content"))

    def test_pre_tool_write_and_multiedit(self):
        out = self.call({"hook_event_name": "PreToolUse", "tool_name": "MultiEdit",
                         "tool_input": {"file_path": "src/pages/Home.tsx", "edits": [{"old_string": "a", "new_string": "The Uber for coaches"}]}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_describe_masks_url_query(self):
        out = lib.describe([({"id": "x", "message": "m"}, "see https://h.example/p?token=abc123#frag")])
        self.assertNotIn("abc123", out)
        self.assertIn("https://h.example/p?", out)

    def test_quoted_curl_url_counts_as_seen(self):
        entries = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                    "input": {"command": 'curl -s "https://docs.acme.io/setup" | head\nls'}}]}}]
        seen, _ = hook.session_facts(entries)
        self.assertIn("https://docs.acme.io/setup", seen)

    def test_pre_tool_agent_model(self):
        out = self.call({"hook_event_name": "PreToolUse", "tool_name": "Agent",
                         "tool_input": {"description": "d", "prompt": "p", "model": "fable"}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("never-fable-subagent", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.call({"hook_event_name": "PreToolUse", "tool_name": "Agent",
                                     "tool_input": {"description": "d", "prompt": "model: fable", "model": "sonnet"}}))

    def test_pre_tool_quiet_on_good(self):
        self.assertIsNone(self.call({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                     "tool_input": {"command": "npm test"}}))
        self.assertIsNone(self.call({"hook_event_name": "PreToolUse", "tool_name": "Read",
                                     "tool_input": {"file_path": "x"}}))

    def test_pre_tool_reason_has_no_secret(self):
        key = lib.expand_fakes("{{fake:github}}")
        out = self.call({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                         "tool_input": {"command": f"curl -H 'Authorization: token {key}' https://api.github.com"}})
        self.assertNotIn(key, json.dumps(out))

    # PostToolUse
    def test_post_tool_warns_commit_format(self):
        out = self.call({"hook_event_name": "PostToolUse", "tool_name": "Bash", "agent_id": "a1",
                         "tool_input": {"command": "git commit -m 'stuff'"}})
        self.assertIn("commit-message-format", out["hookSpecificOutput"]["additionalContext"])

    def test_narration_nudged_once_per_turn(self):
        t = self.transcript([prompt("build it"), tool_call("m1", "t1", "Bash", {"command": "ls"}, text="Let me look around.")])
        base = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                "transcript_path": t, "session_id": "s1", "tool_use_id": "t1"}
        first = self.call(base)
        self.assertIn("narration-while-working", first["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.call(base))

    def test_session_title_line_is_not_narration(self):
        title = "**Finish the audit**\nThis starts a new chat that books the cloud work."
        name = "mcp__ccd_session__start_session"
        t = self.transcript([prompt("spawn a chat"), tool_call("m1", "t1", name, {"title": "x"}, text=title)])
        self.assertIsNone(self.call({"hook_event_name": "PostToolUse", "tool_name": name, "tool_input": {"title": "x"},
                                     "transcript_path": t, "session_id": "s2", "tool_use_id": "t1"}))
        t = self.transcript([prompt("spawn a chat"), tool_call("m1", "t1", "Bash", {"command": "ls"}, text=title)])
        out = self.call({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                         "transcript_path": t, "session_id": "s3", "tool_use_id": "t1"})
        self.assertIn("narration-while-working", out["hookSpecificOutput"]["additionalContext"])
        packed = "**Title**\nI'll read the files. Then I'll grep the tests. Then commit."
        t = self.transcript([prompt("spawn a chat"), tool_call("m1", "t1", name, {"title": "x"}, text=packed)])
        out = self.call({"hook_event_name": "PostToolUse", "tool_name": name, "tool_input": {"title": "x"},
                         "transcript_path": t, "session_id": "s4", "tool_use_id": "t1"})
        self.assertIn("narration-while-working", out["hookSpecificOutput"]["additionalContext"])

    def test_no_narration_quiet(self):
        t = self.transcript([prompt("build it"), tool_call("m1", "t1", "Bash", {"command": "ls"})])
        self.assertIsNone(self.call({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                                     "transcript_path": t, "session_id": "s1", "tool_use_id": "t1"}))

    # Stop
    def stop(self, entries, **kw):  # Stop never blocks; returns what the next prompt is told
        out = self.call(dict({"hook_event_name": "Stop", "transcript_path": self.transcript(entries), "session_id": "s"}, **kw))
        assert out is None, out
        nxt = self.call({"hook_event_name": "UserPromptSubmit", "prompt": "next", "session_id": "s"})
        return {"reason": nxt["hookSpecificOutput"]["additionalContext"]} if nxt else None

    def test_stop_never_blocks_and_feeds_next_prompt_once(self):
        out = self.stop([prompt("go"), reply("Built. The migration will take about 2 hours.")])
        self.assertIn("time-estimate-in-reply", out["reason"])
        self.assertIn("Don't redo it", out["reason"])
        self.assertIsNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "again", "session_id": "s"}))

    def test_saved_hits_are_per_session(self):
        self.call({"hook_event_name": "Stop", "transcript_path": self.transcript([prompt("go"), reply("About 2 hours.")]),
                   "session_id": "a"})
        self.assertIsNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "x", "session_id": "b"}))

    def test_stop_skips_subagents_but_checks_after_another_hook_blocked(self):
        entries = [prompt("go"), reply("This will take about 2 hours.")]
        self.assertIsNone(self.stop(entries, agent_id="sub"))
        self.assertIn("time-estimate-in-reply", self.stop(entries, stop_hook_active=True)["reason"])

    def test_subagent_prompt_leaves_saved_hits(self):
        self.call({"hook_event_name": "Stop", "transcript_path": self.transcript([prompt("go"), reply("About 2 hours.")]),
                   "session_id": "s"})
        self.assertIsNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "x", "session_id": "s", "agent_id": "a"}))
        self.assertIsNotNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "x", "session_id": "s"}))

    def test_corrupt_or_stale_saved_hits_are_dropped_quietly(self):
        sp = hook.state_path({"session_id": "s"}, "reply-hits")
        with open(sp, "w") as f:
            f.write("{not json")
        self.assertIsNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "x", "session_id": "s"}))
        self.assertFalse(os.path.exists(sp))
        with open(sp, "w") as f:
            json.dump({"hits": "- old"}, f)
        os.utime(sp, (0, 0))
        self.assertIsNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "x", "session_id": "s"}))

    def test_stop_url_seen_in_tool_result_is_fine(self):
        url = "https://docs.acme-vendor.io/setup"
        ok = [prompt("go"), tool_call("m1", "t1", "WebFetch", {"url": url}), result("t1", "page"), reply(f"Steps: {url}")]
        self.assertIsNone(self.stop(ok))
        bad = [prompt("go"), reply("Steps: https://docs.acme-vendor.io/other")]
        self.assertIn("unverified-url-in-reply", self.stop(bad)["reason"])

    def test_stop_status_in_chat_only_with_page(self):
        status = "**Done:** importer\n**Remaining:** none"
        with_page = [prompt("go"), tool_call("m1", "t1", "Artifact", {"file_path": "/s/status.html"}), result("t1", "ok"), reply(status)]
        self.assertIn("status-in-chat", self.stop(with_page)["reason"])
        self.assertIsNone(self.stop([prompt("go"), reply(status)]))

    def test_stop_only_checks_text_after_last_tool(self):
        entries = [prompt("go"), tool_call("m1", "t1", "Bash", {"command": "ls"}, text="Will take about 2 hours."),
                   result("t1", "ok"), reply("Shipped.")]
        self.assertIsNone(self.stop(entries))

    def test_stop_falls_back_to_last_assistant_message(self):
        self.assertIsNone(self.call({"hook_event_name": "Stop", "last_assistant_message": "Want me to run ship-check?",
                                     "session_id": "s"}))
        out = self.call({"hook_event_name": "UserPromptSubmit", "prompt": "next", "session_id": "s"})
        self.assertIn("permission-question-in-reply", out["hookSpecificOutput"]["additionalContext"])

    # UserPromptSubmit
    def test_prompt_with_secret_adds_context(self):
        out = self.call({"hook_event_name": "UserPromptSubmit", "prompt": lib.expand_fakes("key {{fake:groq}}")})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("vault set", ctx)
        self.assertNotIn(lib.expand_fakes("{{fake:groq}}"), ctx)
        self.assertIsNone(self.call({"hook_event_name": "UserPromptSubmit", "prompt": "ship it"}))

    def test_bad_payload_is_silent(self):
        self.assertIsNone(self.call({"hook_event_name": "Nope"}))
        self.assertIsNone(self.call({"hook_event_name": "Stop", "transcript_path": "/does/not/exist"}))


class PluginModeTest(TempHome):
    def test_plugin_mode_skips_when_installed_in_settings(self):
        os.makedirs(os.path.join(self.tmp.name, ".claude"))
        with open(os.path.join(self.tmp.name, ".claude", "settings.json"), "w") as f:
            json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/correction-checks.py"}]}]}}, f)
        self.assertTrue(hook.installed_in_settings())

    def test_plugin_mode_runs_when_not_installed(self):
        self.assertFalse(hook.installed_in_settings())


if __name__ == "__main__":
    unittest.main()
