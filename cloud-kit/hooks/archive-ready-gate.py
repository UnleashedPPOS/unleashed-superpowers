#!/usr/bin/env python3
"""PreToolUse hook on mcp__ccd_turn__wrap_up: run the archive-ready check before a chat looks finished.

Founder 2026-12-06: before a chat is called finished, check that every ask is done, gaps and unknown
unknowns are hunted, it is ship-checked, QA'd, tested, merged, migrated, deployed, and say whether
the founder has anything left; then give a "this chat can be archived" go-ahead.

Fires (denies the wrap_up once, with the reason telling Claude to run the `archive-ready` skill) when ALL hold:
- the wrap_up has no `ask` (nothing is waiting on the founder, so the chat looks finished);
- since the last real (human) prompt the turn changed something: an edit outside ~/.claude and temp
  dirs, a git commit / push, a gh pr create / merge, a migration or deploy command, a sub-agent or a
  started session;
- the archive-ready skill has not run since that prompt, and this gate has not already fired then;
- the session is not a sub-agent and not a scheduled-task run (the chat sweeper archives those).

A PreToolUse deny is not a Stop block, so the founder never sees a reply twice (rule 2026-11-28).
Silent (allows) on any error.
"""
import json, os, re, sys

HOME = os.path.expanduser("~")
TAG = "[archive-ready-gate]"
SKIP_PREFIXES = (f"{HOME}/.claude/", "/tmp/", "/private/tmp/", "/var/folders/",
                 f"{HOME}/Library/Application Support/Claude/")
EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
SPAWN_TOOLS = {"Agent", "Task", "mcp__ccd_session__start_session"}
CHANGE_CMD = re.compile(
    r"\bgit(?:\s+-{1,2}[\w-]+(?:[= ]\S+)?)*\s+(?:commit|push|merge|rebase)(?=\s|$|[;&|])"
    r"|\bgh\s+pr\s+(?:create|merge|ready)\b"
    r"|\bsupabase\s+(?:db\s+push|migration\s+up|functions\s+deploy)\b|\bvercel\b[^|;&\n]*--prod\b"
    r"|\b(?:wrangler|fly|flyctl)\s+deploy\b|\beas\s+(?:build|submit|update)\b")
SHELL_TOOLS = {"Bash", "mcp__plugin_context-mode_context-mode__ctx_execute",
               "mcp__plugin_context-mode_context-mode__ctx_batch_execute"}
WRAP_UP = "mcp__ccd_turn__wrap_up"
SCHEDULED = re.compile(r"<scheduled-task[\s>]")
ASKED = re.compile(r"<command-name>/?(?:[\w-]+:)?archive-ready</command-name>")
LEADING_REMINDER = re.compile(r"^\s*(<system-reminder>.*?</system-reminder>\s*)+", re.S)
NOT_A_PROMPT = ("<command-name>", "<local-command", "<task-notification>", "<side-sessions-event>",
                "<ci-monitor-event>", "Caveat:", "[Request interrupted")
REASON = (f"{TAG} This turn changed things and the wrap-up has no question for the founder, so the chat "
          "looks finished. Before wrap_up, load the `archive-ready` skill (unleashed-superpowers) and run "
          "all five passes: every ask, gaps and unknown unknowns, shipped means shipped (ship-check, tests, "
          "merged, migrated, deployed, live), nothing left hanging, then fix what you can. Then call "
          "wrap_up again with the verdict (ARCHIVE-READY or NOT READY) in the recap and end your closing "
          "message with the verdict line. This gate fires once per founder message.")


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def is_real_prompt(entry):
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary"):
        return False
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return False
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return False
    t = LEADING_REMINDER.sub("", text_of(content))
    if "</system-reminder>" in t and not t.lstrip().startswith(NOT_A_PROMPT):
        t = t.rpartition("</system-reminder>")[2]
    return bool(t.strip()) and not t.lstrip().startswith(NOT_A_PROMPT)


def load(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def is_scheduled_run(entries):
    """A scheduled-task run opens with a <scheduled-task ...> prompt in one of its first user entries."""
    users = [e for e in entries if e.get("type") == "user"][:3]
    return any(SCHEDULED.search(text_of((e.get("message") or {}).get("content"))) for e in users)


def strings(v):
    """Every string inside a tool input (Bash command, ctx code, ctx batch commands)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)


def blocks(entry, kind):
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        for b in content:
            if isinstance(b, dict) and b.get("type") == kind:
                yield b


def decide(payload):
    """Return the deny reason, or None to allow."""
    if payload.get("agent_id"):
        return None
    ti = payload.get("tool_input") or {}
    if str(ti.get("ask") or "").strip():
        return None
    path = payload.get("transcript_path") or ""
    if not path or not os.path.exists(path):
        return None
    entries = load(path)
    if is_scheduled_run(entries):
        return None
    start = max((i for i, e in enumerate(entries) if is_real_prompt(e)), default=-1)
    if start < 0:
        return None
    changed, wrap_ids = False, set()
    for e in entries[start + 1:]:
        if e.get("type") == "user" and ASKED.search(text_of((e.get("message") or {}).get("content"))):
            return None  # /archive-ready was run as a command this cycle
        for b in blocks(e, "tool_use"):
            name, inp = b.get("name", ""), b.get("input") or {}
            if name == "Skill" and str(inp.get("skill", "")).split(":")[-1] == "archive-ready":
                return None
            if name == WRAP_UP:
                wrap_ids.add(b.get("id"))
            if name in EDIT_TOOLS:
                fp = str(inp.get("file_path") or inp.get("notebook_path") or "")
                if fp and not fp.startswith(SKIP_PREFIXES):
                    changed = True
            elif name in SPAWN_TOOLS:
                changed = True
            elif name in SHELL_TOOLS and any(CHANGE_CMD.search(t) for t in strings(inp)):
                changed = True
        for b in blocks(e, "tool_result"):
            c = b.get("content")
            if b.get("tool_use_id") in wrap_ids and TAG in (c if isinstance(c, str) else json.dumps(c)):
                return None  # already fired once for this founder message
    return REASON if changed else None


def main():
    try:
        payload = json.load(sys.stdin)
        reason = decide(payload)
    except Exception:
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
