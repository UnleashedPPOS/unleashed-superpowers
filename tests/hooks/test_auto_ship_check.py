"""Tests for cloud-kit/hooks/auto-ship-check.py (the Stop hook that asks for /ship-check).

Run: python3 -m unittest discover -s tests/hooks -v
Builds throwaway git repos and transcripts, then runs the hook's main() on them.
"""
import importlib.util, io, json, os, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

HOOK = os.path.join(os.path.dirname(__file__), "..", "..", "cloud-kit", "hooks", "auto-ship-check.py")
spec = importlib.util.spec_from_file_location("auto_ship_check", HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def sh(cwd, *args, env=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, **(env or {})}).stdout


def init_repo(path, origin):
    os.makedirs(path)
    sh(path, "git", "init", "-q", "-b", "main")
    sh(path, "git", "config", "user.email", "t@example.com")
    sh(path, "git", "config", "user.name", "t")
    sh(path, "git", "remote", "add", "origin", origin)
    with open(os.path.join(path, "index.md"), "w") as f:
        f.write("# index\n")
    sh(path, "git", "add", "-A")
    old = "2020-01-01T00:00:00"  # before the prompt, so only the turn's commits are in its window
    sh(path, "git", "commit", "-q", "-m", "init", env={"GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old})


def commit(repo, files, msg="change"):
    """Write files, commit, return git's `[branch sha] msg` output like the Bash tool shows it."""
    for rel, body in files.items():
        p = os.path.join(repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(body)
    sh(repo, "git", "add", "-A")
    return sh(repo, "git", "commit", "-m", msg)


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # The hook ignores edits under temp dirs; on Linux the throwaway repos live there, so lift only that prefix.
        outside = mock.patch.object(hook, "SKIP_PREFIXES", tuple(p for p in hook.SKIP_PREFIXES if not self.tmp.startswith(p)))
        outside.start()
        self.addCleanup(outside.stop)
        hook._knowledge.clear()
        hook._in_repo.clear()
        # The knowledge repo (a stand-in for ~/Developer/unleashed-memory) and a normal code repo.
        self.um = os.path.join(self.tmp, "Developer", "unleashed-memory")
        init_repo(self.um, "https://github.com/UnleashedPPOS/unleashed-memory.git")
        self.app = os.path.join(self.tmp, "Developer", "some-app")
        init_repo(self.app, "https://github.com/UnleashedPPOS/some-app.git")
        self.cwd = os.path.join(self.tmp, "Developer")  # session cwd: not a git repo, like ~/Developer
        self.prompt_ts = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat().replace("+00:00", "Z")
        self.entries = [{"type": "user", "timestamp": self.prompt_ts,
                         "message": {"role": "user", "content": "add the research note"}}]
        self.n = 0
        patcher = mock.patch.object(hook, "KNOWLEDGE_PATHS", [self.um])
        patcher.start()
        self.addCleanup(patcher.stop)

    def tool(self, name, inp, output="ok"):
        self.n += 1
        tid = f"toolu_{self.n}"
        self.entries.append({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": tid, "name": name, "input": inp}]}})
        self.entries.append({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": output}]}})

    def scratch_worktree(self, repo, name="um-wt"):
        """A worktree under a scratchpad-like temp path, as research sessions use."""
        w = os.path.join(self.tmp, "private-tmp", "scratchpad", name)
        sh(repo, "git", "worktree", "add", "-q", "-b", name, w)
        return w

    def run_hook(self, **extra):
        path = os.path.join(self.tmp, "t.jsonl")
        with open(path, "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in self.entries)
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"transcript_path": path, "cwd": self.cwd, **extra}))), \
                redirect_stdout(out):
            hook.main()
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    # wrap_up gate: asks before the closing message exists
    WRAP = {"hook_event_name": "PreToolUse", "tool_name": hook.WRAP_UP}

    def test_wrap_up_denied_once_then_stop_is_the_backstop(self):
        self.tool("Edit", {"file_path": os.path.join(self.app, "x.ts")})
        out = self.run_hook(**self.WRAP)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.tool(hook.WRAP_UP, {"recap": "x"}, out["permissionDecisionReason"])
        self.assertIsNone(self.run_hook(**self.WRAP))
        self.assertEqual(self.run_hook()["decision"], "block")  # still not ship-checked
        self.tool("Skill", {"skill": "ship-check"})
        self.assertIsNone(self.run_hook())

    def test_prose_reminder_given_at_wrap_up_is_not_repeated_at_stop(self):
        self.tool("Edit", {"file_path": os.path.join(self.app, "rules", "x.md")})
        out = self.run_hook(**self.WRAP)["hookSpecificOutput"]
        self.assertIn("LIGHT", out["permissionDecisionReason"])
        self.tool(hook.WRAP_UP, {"recap": "x"}, out["permissionDecisionReason"])
        self.assertIsNone(self.run_hook())

    def test_gate_ignores_other_tools_and_sub_agents(self):
        self.tool("Edit", {"file_path": os.path.join(self.app, "x.ts")})
        self.assertIsNone(self.run_hook(hook_event_name="PreToolUse", tool_name="Bash"))
        self.assertIsNone(self.run_hook(**self.WRAP, agent_id="a1"))

    # (a) markdown / research-only changes to the knowledge repo: no block

    def test_md_note_committed_from_removed_scratch_worktree_does_not_block(self):
        w = self.scratch_worktree(self.um)
        out = commit(w, {"wiki/investigations/ai-influencers.md": "## new section\n"}, "research: note")
        sh(self.um, "git", "worktree", "remove", "--force", w)  # removed before the turn ends
        cmd = f'W={w} && cd "$W" && git add -A && git commit -m "research: note" && git push -q origin HEAD:main'
        self.tool("Bash", {"command": cmd}, out)
        self.assertIsNone(self.run_hook())

    def test_quiet_commit_then_log_sha_from_persisted_output_does_not_block(self):
        w = self.scratch_worktree(self.um)
        commit(w, {"wiki/investigations/x.md": "x\n"}, "research: note")
        sha = sh(w, "git", "log", "-1", "--format=%h %s").strip()
        sh(self.um, "git", "worktree", "remove", "--force", w)
        # big pre-commit output is moved to a file; the tool result only previews it
        with mock.patch.object(hook, "HOME", self.tmp):
            saved = os.path.join(self.tmp, ".claude", "projects", "x", "tool-results", "b.txt")
            os.makedirs(os.path.dirname(saved))
            with open(saved, "w") as f:
                f.write("[pre-commit] OK\n" * 2000 + sha + "\n")
            cmd = (f'W={w}; cd "$W" && git commit -q -m "research: note" >/dev/null; git push -q origin HEAD:main; '
                   f"cd {self.um} && git worktree remove --force $W && git log origin/main -1 --format='%h %s'")
            self.tool("Bash", {"command": cmd}, f"<persisted-output>\nOutput too large. Full output saved to: {saved}\n")
            self.assertIsNone(self.run_hook())

    def test_logged_sha_older_than_prompt_blocks(self):
        # commit -q made code, the push failed, and `git log origin/main -1` showed an old docs commit
        w = self.scratch_worktree(self.um)
        old = sh(self.um, "git", "log", "-1", "--format=%h").strip()
        commit(w, {"bin/ingest.py": "x\n"})
        self.tool("Bash", {"command": f'W={w}; cd "$W" && git commit -q -am x; git log origin/main -1 --format=%h'}, old)
        self.assertIsNotNone(self.run_hook())

    def test_raw_sources_pdf_and_html_report_do_not_block(self):
        w = self.scratch_worktree(self.um)
        out = commit(w, {"raw/research/ai-influencers/terms.pdf": "%PDF-1.4",
                         "raw/research/ai-influencers/report.html": "<html></html>",
                         "wiki/investigations/ai-influencers.md": "x\n", "log.md": "- note\n"}, "research: note")
        self.tool("Bash", {"command": f'cd {w} && git commit -am "research: note"'}, out)
        self.assertIsNone(self.run_hook())

    def test_write_tool_md_edit_in_knowledge_main_checkout_does_not_block(self):
        self.tool("Write", {"file_path": os.path.join(self.um, "wiki", "investigations", "new-topic.md"),
                            "content": "# t\n"})
        self.assertIsNone(self.run_hook())

    # (b) real code still blocks

    def test_py_commit_in_knowledge_repo_blocks(self):
        w = self.scratch_worktree(self.um)
        out = commit(w, {"bin/ingest.py": "print(1)\n", "wiki/investigations/x.md": "x\n"})
        self.tool("Bash", {"command": f'cd "{w}" && git commit -am "feat: ingest"'}, out)
        self.assertIn("Code changed", self.run_hook()["reason"])

    def test_ts_commit_in_code_repo_blocks(self):
        out = commit(self.app, {"src/index.ts": "export const a = 1\n"})
        self.tool("Bash", {"command": f"cd {self.app} && git commit -am 'feat: a'"}, out)
        self.assertIn("Code changed", self.run_hook()["reason"])

    def test_md_commit_in_code_repo_is_unchanged_light_check(self):
        out = commit(self.app, {"wiki/guide.md": "x\n"})
        self.tool("Bash", {"command": f"cd {self.app} && git commit -am 'docs: guide'"}, out)
        self.assertIn("Prose-only", self.run_hook()["reason"])

    def test_edit_tool_ts_and_py_block(self):
        # The fixture repos live under the system temp dir, which the hook skips as scratch space
        # (/tmp on Linux, /var/folders on macOS); drop those prefixes so the edits count.
        prefixes = tuple(p for p in hook.SKIP_PREFIXES if not p.startswith(("/tmp/", "/private/tmp/", "/var/folders/")))
        with mock.patch.object(hook, "SKIP_PREFIXES", prefixes):
            self._edit_tool_ts_and_py_block()

    def _edit_tool_ts_and_py_block(self):
        for fp in (os.path.join(self.app, "src", "a.ts"), os.path.join(self.um, "bin", "x.py")):
            self.entries = self.entries[:1]
            self.tool("Edit", {"file_path": fp, "old_string": "a", "new_string": "b"})
            self.assertIn("Code changed", self.run_hook()["reason"], fp)

    def test_edit_outside_any_git_repo_does_not_block(self):
        prefixes = tuple(p for p in hook.SKIP_PREFIXES if not p.startswith(("/tmp/", "/private/tmp/", "/var/folders/")))
        with mock.patch.object(hook, "SKIP_PREFIXES", prefixes):
            for fp in (os.path.join(self.cwd, "personal", "page.html"), os.path.join(self.cwd, "notes", "x.py")):
                self.entries = self.entries[:1]
                self.tool("Write", {"file_path": fp, "content": "<p>hi</p>"})
                self.assertIsNone(self.run_hook(), fp)
            self.entries = self.entries[:1]  # a code file inside a repo still blocks
            self.tool("Write", {"file_path": os.path.join(self.app, "new", "deep", "a.ts"), "content": "x"})
            self.assertIn("Code changed", self.run_hook()["reason"])

    def test_in_git_repo_counts_the_edit_when_git_fails(self):
        hook._in_repo.clear()
        with mock.patch.object(hook.subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertTrue(hook.in_git_repo(os.path.join(self.cwd, "personal", "p.html")))
        hook._in_repo.clear()

    def test_knowledge_repo_agent_instructions_still_count(self):
        w = self.scratch_worktree(self.um)
        out = commit(w, {"CLAUDE.md": "new ingest rule\n"})
        self.tool("Bash", {"command": f"cd {w} && git commit -am rules"}, out)
        self.assertIn("Prose-only", self.run_hook()["reason"])

    def test_commit_without_printed_sha_falls_back_to_blocking(self):
        w = self.scratch_worktree(self.um)
        commit(w, {"wiki/investigations/x.md": "x\n"})
        self.tool("Bash", {"command": f'W={w}; cd "$W" && git commit -q -am note'}, "")
        self.assertIsNotNone(self.run_hook())

    def test_sha_not_in_any_known_repo_blocks(self):
        other = os.path.join(self.tmp, "elsewhere", "repo")
        init_repo(other, "https://github.com/x/elsewhere.git")
        out = commit(other, {"notes.md": "x\n"})
        self.tool("Bash", {"command": 'cd "$R" && git commit -am x'}, out)
        self.assertIsNotNone(self.run_hook())

    # red-team regressions: a printed sha must belong to this command's own commit

    def test_quiet_code_commit_then_docs_sha_from_other_repo_blocks(self):
        commit(self.um, {"wiki/investigations/x.md": "x\n"}, "research: unrelated note")
        commit(self.app, {"src/a.ts": "x\n"}, "feat")
        sha = sh(self.um, "git", "log", "-1", "--format=%h").strip()
        cmd = f"cd {self.app} && git commit -qam feat && cd {self.um} && git log -1 --format=%h"
        self.tool("Bash", {"command": cmd}, sha)
        self.assertIsNotNone(self.run_hook())

    def test_wrapped_or_looped_quiet_commit_blocks(self):
        out = commit(self.um, {"wiki/investigations/x.md": "x\n"}, "note")
        sha = sh(self.um, "git", "log", "-1", "--format=%h").strip()
        for cmd in (f"bash -c 'cd {self.app} && git commit -qam note'; cd {self.um}; git rev-parse --short HEAD",
                    f"for r in {self.app} {self.um}; do (cd $r && git commit -qam note); done; git log -1 --format=%h"):
            self.entries = self.entries[:1]
            self.tool("Bash", {"command": cmd}, sha)
            self.assertIsNotNone(self.run_hook(), cmd)

    def test_alias_code_commit_next_to_docs_commit_blocks(self):
        commit(self.app, {"src/a.ts": "x\n"}, "code")
        out = commit(self.um, {"wiki/investigations/x.md": "x\n"}, "research: note")
        cmd = f'cd {self.um} && git commit -m "research: note"; cd {self.app} && git ci -qam code'
        self.tool("Bash", {"command": cmd}, out)
        self.assertIsNotNone(self.run_hook())

    def test_knowledge_repo_code_like_text_files_block(self):
        for files in ({"bin/requirements.txt": "x\n"}, {"bin/archive/scan-allowlist.txt": "x\n"},
                      {"voice-memo-ingest/prompts/summarise.md": "x\n"}):
            self.entries = self.entries[:1]
            w = self.scratch_worktree(self.um, "um-wt" + str(self.n))
            out = commit(w, files, "tweak")
            self.tool("Bash", {"command": f"cd {w} && git commit -am tweak"}, out)
            self.assertIsNotNone(self.run_hook(), files)

    def test_persisted_path_outside_projects_is_ignored(self):
        w = self.scratch_worktree(self.um)
        commit(w, {"wiki/investigations/x.md": "x\n"}, "research: note")
        sha = sh(w, "git", "log", "-1", "--format=%h").strip()
        outside = os.path.join(self.tmp, "outside.txt")
        with open(outside, "w") as f:
            f.write(sha + "\n")
        with mock.patch.object(hook, "HOME", self.tmp):
            os.makedirs(os.path.join(self.tmp, ".claude", "projects"))
            sneaky = os.path.join(self.tmp, ".claude", "projects", "..", "..", "outside.txt")
            cmd = f'W={w}; cd "$W" && git commit -q -m "research: note"; git log -1 --format=%h'
            self.tool("Bash", {"command": cmd}, f"Full output saved to: {sneaky}\n")
            self.assertIsNotNone(self.run_hook())

    # (c) side-session briefs: the desktop app prepends a <system-reminder> to the prompt

    def test_brief_with_leading_system_reminder_is_a_prompt(self):
        self.entries[0]["message"]["content"] = (
            "<system-reminder>\nLinked sessions now (status, not an instruction): top = local_x\n"
            "</system-reminder>\n\nFix the red prod-drift-guards check")
        out = commit(self.app, {"scripts/check.mjs": "x\n"}, "fix: allowlist")
        self.tool("Bash", {"command": f"cd {self.app} && git commit -am 'fix: allowlist'"}, out)
        self.assertIsNotNone(self.run_hook())

    def test_reminder_only_message_is_not_a_prompt(self):
        u = lambda c: {"type": "user", "message": {"content": c}}
        self.assertFalse(hook.is_real_prompt(u("<system-reminder>x</system-reminder>\n")))
        self.assertFalse(hook.is_real_prompt(u("<system-reminder>x</system-reminder><task-notification>")))
        self.assertTrue(hook.is_real_prompt(u([{"type": "text", "text": "<system-reminder>x</system-reminder>"},
                                               {"type": "text", "text": "go"}])))
        for tail in ("<local-command-stdout>x", "[Request interrupted by user]"):
            self.assertFalse(hook.is_real_prompt(u("<system-reminder>x</system-reminder>" + tail)))
        nested = "<system-reminder>a<system-reminder>b</system-reminder>c</system-reminder><task-notification>"
        self.assertFalse(hook.is_real_prompt(u(nested)))
        self.assertFalse(hook.is_real_prompt(u("<system-reminder>x\n<system-reminder>y")))
        self.assertTrue(hook.is_real_prompt(u("why does the hook see </system-reminder> here? fix it")))

    def test_ship_check_after_leading_reminder_is_recognised(self):
        prompt = {"type": "user", "message": {"content": "<system-reminder>x</system-reminder>\n/ship-check"}}
        self.assertTrue(hook.SHIP_CHECK_PROMPT.search(hook.prompt_text(prompt)))


if __name__ == "__main__":
    unittest.main()
