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
A look.json with findings needs `accepted: <why each one is fine>` after it. It must be a look at the address in the
`deployed` line, never at a copy on this computer or network.

Exit 0 finished, 2 finished except for what waits on the founder, 1 not finished.
This reads what was written down. It catches missing, empty and self-contradicting proof, not a lie: the outside
checker looking at the live thing is what catches that.
"""
import ipaddress
import json
import os
import re
import sys
from urllib.parse import urlsplit

STEPS = ("reviewed", "ship-checked", "merged", "migrated", "deployed", "switched on")
MAY_BE_NA = {"migrated", "deployed"}
MAY_WAIT = {"merged", "migrated", "deployed", "switched on"}
WAITS = {"legal": "legal wording", "sending": "sending to people", "spending": "spending money", "deleting": "deleting"}
LINE = re.compile(r"^\s*[-*]?\s*(" + "|".join(STEPS) + r"|final check)\s*:\s*([^|\n]*?)\s*(?:\|\s*(.*?)\s*)?$", re.I)
PROMISE = re.compile(r"\b(should|will|would|expected|expect|probably|presumably|assum\w+|todo|tbc|pending|soon|not yet|to follow)\b", re.I)
CHECKABLE = re.compile(r"\d|https?://|[\w.-]+/[\w.-]+|\w\s*=\s*\w|\"[^\"]+\"")
# What proof says when the step did NOT happen. Good news in the same words ("0 open", "no errors", "3 found, all
# fixed") and names that only contain them (addresses, paths, some_table_name) are taken out first.
TROUBLE = (r"(?:open|left|remaining|outstanding|unresolved|unfixed|pending|blockers?|findings?|issues?|problems?|bugs?|conflicts?"
           r"|fail(?:s|ed|ing|ures?)?|errors?|crash(?:es|ed)?|regressions?|drift)")
FILLER = r"(?:(?!but\b|and\b|with\b|\d)[\w-]+\s+){0,2}"
GOOD_NEWS = re.compile(
    r"\bno (?:downtime|one (?:was )?affected)\b|\bnone of (?:the )?(?:\w+\s+){1,2}" + TROUBLE + r"\b(?:\s+" + TROUBLE + r"\b)*"
    r"|\b(?:0|no|none|zero|nothing|without)\s+" + FILLER + TROUBLE + r"\b(?:\s+" + TROUBLE + r"\b)*"
    r"|\b(?:" + TROUBLE + r"|exit(?: code)?)\s*[:=]\s*(?:0|none)\b(?!\.\d)"
    r"|\b\d+\s+" + FILLER + TROUBLE + r",?\s+(?:all\s+|both\s+|now\s+)*(?:fixed|resolved|closed|cleared)\b", re.I)
NAMES = re.compile(r"https?://[^\s,;)]+|(?<!\S)[\w.-]*(?:/[\w.-]+)+|\b\w+_\w+\b")
HAPPENED = (r"(?:in|on|up|live|merged|applied|deployed|shippable|reviewed|read|passed|passing|done|run|running|ready|approved|finished"
            r"|complete|completed|working|works|reachable|found|there|switched|enabled|active|released|shipped|set)")
DID_NOT = re.compile(r"(?:\b(?:not|never|nobody|no one)|n['\u2019]t)\s+(?:(?:yet|been|has|have|was|fully|all)\s+){0,2}" + HAPPENED + r"\b"
                     r"|\bun(?:merged|applied|deployed|reviewed|released|approved|finished)\b", re.I)
WENT_WRONG = re.compile(
    r"\b(?:fail(?:s|ed|ing|ures?)?|errors?|errored|crash(?:es|ed|ing)?|broken|blocked|rejected|refused|unresolved|unfixed|outstanding"
    r"|rolled back|reverted|unreachable|offline|time[sd]? ?out|red(?! team))(?![\w-])"
    r"|\b(?:is|are|was|went|still) down\b|\bconflicts?\b|\bstill (?:returns?|shows?|serves?|runs?|running|on)\b"
    r"|\b(?:returns?|returned|gives?|gave|gets?|got|answers?|answered|responds?|responded|shows?|says?|status|http|code|with|:|=|->)"
    r"\s*(?:with\s+|an?\s+|http\s+|status\s+|code\s+)*[45]\d\d\b(?!\s+(?:rows|people|users|items|results|records|contacts))"
    r"|\b[45]\d\d\s+(?:errors?|not found|forbidden|unauthori[sz]ed|bad gateway|internal)\b", re.I)
STILL_OPEN = re.compile(
    r"\b(?!0\b)(?:\d+|one|two|three|four|five|some|several|many)\s+(?:[\w-]+\s+){0,3}(?:open|left|remain(?:s|ing)?)\b(?! source)"
    r"|\b(?:open|left|remaining|blockers?)\s*[:=]\s*(?!0\b)\w|\b(?:is|are|still) open\b"
    r"|\bchanges? requested\b|\brequest(?:s|ed) changes\b|\b(?:review|verdict|answer|result)\s*(?:[:=]|is|was)\s*(?:no|fail)\b|\bsaid no\b"
    r"|\bdo(?: not|n['\u2019]t) (?:ship|merge)\b|\bverdict\s*[:=]\s*(?:stop|hold|reject)|\b(?:returns?|shows?|serves?) (?:the |an )?old\b", re.I)
COUNTED = re.compile(r"\b(?!0\b)\d+\s+(?:[\w-]+\s+)?blockers?\b|\b(?!0\b)\d+\s+(?:critical|major|serious|high|blocking)\s+(?:findings?|issues?|bugs?|problems?)\b", re.I)
BAD_ANSWER = re.compile(r"https?://[^\s,;)]+\s+(?:->\s*)?[45]\d\d\b")
NOT_MERGED = re.compile(r"\b(?:open|draft|queued|awaiting|waiting|without merging|closed without)\b|\bclosed\b(?! (?:by|as|with|after) merg| when merged)|\b(?:merged|squashed) (?:in)?to (?!(?:origin/)?(?:main|master)\b)[a-z]\S*", re.I)
NOTHING = r"(?:0(?:\.0+)?|zero|no|none|null|nil|undefined)"
IS_OFF = re.compile(
    r"\b(?:off|false|disabled|inactive|paused|unset|not set|empty|no one|nobody|dark(?! (?:mode|theme))|missing|absent|deactivated|staging|preview|kill switch)(?![\w-])"
    r"|\b(?:0|zero|no)(?: ?%| (?:percent|users?|people|members?|customers?|accounts?)\b)"
    r"|[=:]\s*[\"']?(?:" + NOTHING + r"|n|f)[\"']?(?![\w%-]|\.\d)|=\s*(?:\"\"|'')"
    r"|\b(?:at|to|is|are|was|reads?|returns?|returned|equals?)\s+" + NOTHING + r"(?![\w-]|\.\d)", re.I)
MERGE_TALK = re.compile(r"https?://github\.com/\S+|\b(merged|squash\w*|pr|pull request|in|on|to|is|origin|main|sha|commit|deployed|and|the|branch)\b"
                        r"|#\d+|\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b|[^\w#]+|#|_", re.I)


def section(text):
    """Only the lines under `## Finished`, when there is such a heading."""
    m = re.search(r"^#+\s*Finished\b.*?$(.*?)(?=^#+\s|\Z)", text, re.S | re.M | re.I)
    return m.group(1) if m else text


def host_of(url):
    """The host to compare, or None for an address only this computer or this network can open."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    try:
        return host if ipaddress.ip_address(host).is_global else None
    except ValueError:
        pass
    if "." not in host or host.endswith((".localhost", ".local", ".lan", ".internal", ".home", ".test")):
        return None
    return host[4:] if host.startswith("www.") else host


def addresses(proof):
    return [u.rstrip(".") for u in re.findall(r"(?:https?|file)://[^\s,;)]+", proof)]


def contradiction(step, proof):
    """What the proof itself says against the step, or None."""
    if any(host_of(u) is None for u in addresses(proof)):
        return f"{step}: that address is on this computer or network, not live: {proof}"
    said = GOOD_NEWS.sub(" ", proof)
    if step == "switched on" and (IS_OFF.search(said) or DID_NOT.search(said)):
        return f"switched on: the proof says it is off: {proof}"
    said = NAMES.sub(" ", said)
    if (BAD_ANSWER.search(proof) or COUNTED.search(said) and not GOOD_NEWS.search(proof) or DID_NOT.search(said) or WENT_WRONG.search(said) or STILL_OPEN.search(said)
            or step == "merged" and NOT_MERGED.search(said)):
        return f"{step}: the proof says otherwise: {proof}"
    return None


def check_look(proof, base, deployed):
    m = re.search(r"look=(.+?look\.json)", proof)
    if not m:
        if re.search(r"no screen:\s*\S.{7,}", proof, re.I):
            return contradiction("final check", re.sub(r"no screen:", "", proof, flags=re.I))
        return "final check: say look=<look.json>, or `no screen:` and what was run live"
    path = os.path.join(base, os.path.expanduser(m.group(1)))
    try:
        with open(path, encoding="utf-8") as f:
            look = json.load(f)
        views = look["views"]
        pictures = [p for v in views for p in v["pictures"]]
        found = [f"{v['width']}: {x['what']}" for v in views for x in v["found"]]
        url = look.get("url")
    except (OSError, ValueError, KeyError, TypeError):
        return f"final check: cannot read {m.group(1)}"
    if {v["width"] for v in views} != {"phone", "desktop"} or not pictures:
        return "final check: needs pictures at phone and desktop width"
    if not url or not isinstance(url, str):
        return "final check: the look does not say which address it opened"
    if host_of(url) is None:
        return f"final check: the look was at a copy on this computer or network, not the live address: {url}"
    state, said = deployed
    live = {h for h in map(host_of, addresses(said)) if h and h != "github.com"}
    if live and host_of(url) not in live:
        return f"final check: the look was at {url}, not the deployed address ({', '.join(sorted(live))})"
    if not live and state.upper() == "DONE":
        return "final check: write the live address in the deployed line, so the look can be compared with it"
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
        elif PROMISE.search(GOOD_NEWS.sub(" ", proof)):
            problems.append(f"{step}: that is a promise, not proof: {proof}")
        elif not CHECKABLE.search(proof):
            problems.append(f"{step}: nothing in the proof can be checked: {proof}")
        elif contradiction(step, proof):
            problems.append(contradiction(step, proof))
        elif step == "switched on" and not MERGE_TALK.sub("", proof):
            problems.append("switched on: merged or deployed is not switched on; read it back from the running system")
    state, proof = rows.get("final check", ("", ""))
    if state.upper() != "YES":
        problems.append(f"final check: {state or 'not run'}{' - ' + proof if proof else ''}")
    else:
        bad = check_look(proof, base, rows.get("deployed", ("", "")))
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
