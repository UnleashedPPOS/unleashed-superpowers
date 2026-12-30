#!/usr/bin/env python3
"""PreToolUse hook on Skill: a skill the founder paused on the Crew page is not used.

Reads ~/.claude/crew/paused.json (written by scripts/crew/sync.py), a list of skill ids.
No file, or anything unreadable: every skill is allowed."""
import json, os, sys

PAUSED = os.path.expanduser("~/.claude/crew/paused.json")


def check(tool_input, paused):
    name = str((tool_input or {}).get("skill") or "")
    for skill_id in paused:
        called = skill_id.replace(":command:", ":", 1)      # a command is called as pack:name
        if name and (name == called or (":" not in name and called.split(":", 1)[-1] == name)):
            return f"'{name}' is paused on the Crew page. Do the job without it."
    return None


def main():
    try:
        with open(os.environ.get("CREW_PAUSED", PAUSED)) as f:
            why = check(json.load(sys.stdin).get("tool_input"), json.load(f))
    except Exception:
        return
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": why}}))


if __name__ == "__main__":
    main()
