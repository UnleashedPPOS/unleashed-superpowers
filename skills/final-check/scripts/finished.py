#!/usr/bin/env python3
"""Is it finished? Reads the seven `## Finished` lines from a file (or stdin with -) and answers.

  ## Finished
  - reviewed: DONE | second reader on 1a2b3c4, 0 open
  - ship-checked: DONE | .claude/ship-check-reports/2026-12-31-export.md
  - merged: DONE | 5d6e7f8 is in origin/main
  - migrated: N/A | no database change
  - deployed: DONE | https://app.example.com/version returns 5d6e7f8
  - switched on: DONE | live settings read back export=true
  - final check: YES | look=/abs/path/look.json

States: DONE, N/A (only migrated and deployed), NOT DONE, and WAITING <reason>, where the reason is one of the
four things only the founder may release: legal, sending, spending, deleting. Reviewed and ship-checked never wait.
`final check` is YES or NO, with `look=<look.json>` for a screen or `no screen: <what was run live>`.
A look.json with findings needs `accepted: <why each one is fine>` after it.

Exit 0 finished, 2 finished except for what waits on the founder, 1 not finished.
This reads what was written down. It catches missing, empty and self-contradicting proof, not a lie: the outside
checker looking at the live thing is what catches that.
"""
import json
import os
import re
import sys

STEPS = ("reviewed", "ship-checked", "merged", "migrated", "deployed", "switched on")
MAY_BE_NA = {"migrated", "deployed"}
MAY_WAIT = {"merged", "migrated", "deployed", "switched on"}
WAITS = {"legal": "legal wording", "sending": "sending to people", "spending": "spending money", "deleting": "deleting"}
LINE = re.compile(r"^\s*[-*]?\s*(" + "|".join(STEPS) + r"|final check)\s*:\s*([^|\n]*?)\s*(?:\|\s*(.*?)\s*)?$", re.I)
PROMISE = re.compile(r"\b(should|will|would|expected|expect|probably|presumably|assum\w+|todo|tbc|pending|soon|not yet|to follow)\b", re.I)
CHECKABLE = re.compile(r"\d|https?://|[\w.-]+/[\w.-]+|\w\s*=\s*\w|\"[^\"]+\"")
IS_OFF = re.compile(r"\b(off|false|disabled|inactive|paused|not enabled|not active|unset|0 ?%)(?![\w-])", re.I)
MERGE_TALK = re.compile(r"https?://github\.com/\S+|\b(merged|squash\w*|pr|pull request|in|on|to|is|origin|main|sha|commit|deployed|and|the|branch)\b"
                        r"|#\d+|\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b|[^\w#]+|#|_", re.I)


def section(text):
    """Only the lines under `## Finished`, when there is such a heading."""
    m = re.search(r"^#+\s*Finished\b.*?$(.*?)(?=^#+\s|\Z)", text, re.S | re.M | re.I)
    return m.group(1) if m else text


def check_look(proof, base):
    m = re.search(r"look=(.+?look\.json)", proof)
    if not m:
        if re.search(r"no screen:\s*\S.{7,}", proof, re.I):
            return None
        return "final check: say look=<look.json>, or `no screen:` and what was run live"
    path = os.path.join(base, os.path.expanduser(m.group(1)))
    try:
        with open(path, encoding="utf-8") as f:
            look = json.load(f)
        views = look["views"]
        pictures = [p for v in views for p in v["pictures"]]
        found = [f"{v['width']}: {x['what']}" for v in views for x in v["found"]]
    except (OSError, ValueError, KeyError, TypeError):
        return f"final check: cannot read {m.group(1)}"
    if {v["width"] for v in views} != {"phone", "desktop"} or not pictures:
        return "final check: needs pictures at phone and desktop width"
    here = os.path.dirname(path)
    if not all(os.path.isfile(p) or os.path.isfile(os.path.join(here, os.path.basename(p))) for p in pictures):
        return "final check: a picture is missing"
    if found and not re.search(r"accepted:\s*\S.{7,}", proof, re.I):
        return f"final check: the screen still has: {'; '.join(found[:3])}"
    return None


def judge(text, base="."):
    """-> (exit code, problems, waiting)"""
    rows, problems, waiting = {}, [], []
    for line in section(text).splitlines():
        m = LINE.match(line)
        if m:
            name = m.group(1).lower()
            if name in rows:
                problems.append(f"{name}: written twice")
            rows[name] = (m.group(2).strip().strip("*`"), (m.group(3) or "").strip())
    for step in STEPS:
        if step not in rows:
            problems.append(f"{step}: no line for it")
            continue
        state, proof = rows[step]
        upper = state.upper()
        if upper == "N/A":
            if step not in MAY_BE_NA:
                problems.append(f"{step}: cannot be N/A")
            elif not proof:
                problems.append(f"{step}: N/A needs a reason")
        elif upper.startswith("WAITING"):
            reason = state[7:].strip(" ():").lower()
            if step not in MAY_WAIT:
                problems.append(f"{step}: cannot wait")
            elif reason not in WAITS:
                problems.append(f"{step}: waiting is only for {', '.join(WAITS)}, not '{reason or 'no reason'}'")
            elif not proof:
                problems.append(f"{step}: say what the founder must say yes to")
            else:
                waiting.append(f"{step} ({WAITS[reason]}): {proof}")
        elif upper != "DONE":
            problems.append(f"{step}: {state or 'empty'}{' - ' + proof if proof else ''}")
        elif not proof:
            problems.append(f"{step}: DONE without proof")
        elif PROMISE.search(proof):
            problems.append(f"{step}: that is a promise, not proof: {proof}")
        elif not CHECKABLE.search(proof):
            problems.append(f"{step}: nothing in the proof can be checked: {proof}")
        elif step == "switched on" and IS_OFF.search(proof):
            problems.append(f"switched on: the proof says it is off: {proof}")
        elif step == "switched on" and not MERGE_TALK.sub("", proof):
            problems.append("switched on: merged or deployed is not switched on; read it back from the running system")
    state, proof = rows.get("final check", ("", ""))
    if state.upper() != "YES":
        problems.append(f"final check: {state or 'not run'}{' - ' + proof if proof else ''}")
    else:
        bad = check_look(proof, base)
        if bad:
            problems.append(bad)
    return (1 if problems else 2 if waiting else 0), problems, waiting


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 1
    try:
        if argv[0] == "-":
            text, base = sys.stdin.read(), "."
        else:
            with open(argv[0], encoding="utf-8") as f:
                text, base = f.read(), os.path.dirname(os.path.abspath(argv[0]))
    except OSError as e:
        print(f"NOT FINISHED: cannot read the ledger ({e.strerror})")
        return 1
    code, problems, waiting = judge(text, base)
    print({0: "FINISHED", 1: "NOT FINISHED", 2: "FINISHED EXCEPT WHAT WAITS ON THE FOUNDER"}[code])
    for p in problems:
        print(f"- {p}")
    for w in waiting:
        print(f"- waits: {w}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
