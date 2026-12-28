#!/usr/bin/env python3
"""Makes every chat learn from drafts Elliot corrected (founder 2026-12-27: "none of them learning from its old mistakes").

UserPromptSubmit: he asks for a message -> the saved lessons go in front of the chat, before it writes.
                  he answers a reply that held a draft -> the chat is told to save what he changed, this turn.
PreToolUse (email tools): text holding wording he already took out once is refused, with the lesson.

Reads only the local copy (~/.claude/state/draft-lessons.json, kept fresh by `draft-lessons`): no network
here, a stale copy starts one background refresh. Never blocks a reply. Any error means silence, exit 0.
"""
import hashlib, html, json, os, re, subprocess, sys, time, unicodedata

STATE = os.environ.get("DRAFT_LESSONS_STATE") or os.path.expanduser("~/.claude/state")
CACHE = os.path.join(STATE, "draft-lessons.json")
TOOL = os.path.expanduser("~/.claude/bin/draft-lessons")
STALE_S, REPEAT_S, MAX_RULES = 3600, 7200, 40

THING = (r"(?:messages?|emails?|e-mails?|dms?|texts?|repl(?:y|ies)|posts?|captions?|letters?|whatsapps?|drafts?|"
         r"follow[- ]?ups?|cover note|outreach|copy|journal (?:note|entry))")
ASK = re.compile(
    r"\b(?:write|draft|redraft|reword|rewrite|rephrase|word|compose|send|make|give|change|shorten|improve|prepare|do|need|create)\b"
    r"(?:[^\w']+[\w']+){0,8}?[^\w']+'?" + THING + r"\b"
    r"|\b(?:repl(?:y|ies)|respond|write back|message|email|text|dm)\s+(?:to\s+)?(?:him|her|them|this|that|it|the|my|[a-z]+ (?:back|about|saying))\b"
    r"|\bwhat (?:should|shall|do|can|could|would) (?:i|we) (?:say|reply|send|write|message|put)\b", re.I)
GO = re.compile(r"^\W*(?:yes|yep|yeah|ok(?:ay)?|perfect|great|good|lovely|nice|love it|thanks?|thank you|cheers|sent|done|send(?: it| \d+)?|go(?: ahead)?)\b", re.I)
GREETING = re.compile(r"^[>\s*\"“]{0,20}(?:hi|hey|hello|dear|good (?:morning|afternoon|evening))\b[^\n]{0,60}[,!\n]", re.I | re.M)
SIGN_OFF = re.compile(r"\b(?:cheers|thanks|kind(?:est)? regards|best|speak soon),?\s*\n?[>\s]*elliot\b", re.I)
EMAIL_TOOL = re.compile(r"(?:create_draft|update_draft|send_message|reply|forward)$")
# Any person's message can carry these rules, so an email tool is judged on every kind but posts.
EMAIL_KINDS = {"all", "personal", "email_cold", "email_followup", "friends"}


def plain(markup):
    """An HTML body as the reader sees it, so banned wording can't hide behind tags or entities."""
    return html.unescape(re.sub(r"<[^>]*>", "", re.sub(r"(?i)<(?:br|/?p|/?div|/?t[dr]|/?li)\b[^>]*>", " ", markup)))


def flat(text):
    out = unicodedata.normalize("NFKC", text or "").translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"'})
    return re.sub(r"\s+", " ", out).lower()


def lessons():
    try:
        with open(CACHE) as f:
            data = json.load(f)
        age = time.time() - data["ts"]
        found = [x for x in data["lessons"] if x.get("rule")]
    except (OSError, ValueError, KeyError, TypeError):
        found, age = [], float("inf")
    if age > STALE_S and os.path.exists(TOOL) and not os.environ.get("DRAFT_LESSONS_STATE"):
        mark = CACHE + ".refreshing"
        if not os.path.exists(mark) or time.time() - os.path.getmtime(mark) > 600:
            os.makedirs(STATE, exist_ok=True)
            open(mark, "w").close()
            subprocess.Popen([sys.executable, TOOL, "refresh"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    return found


def asks_for_message(text):
    return bool(ASK.search(re.sub(r"<pasted_content.*?</pasted_content[^>]*>", " ", text, flags=re.S)))


def holds_draft(reply):
    quoted = " ".join(l.lstrip("> ") for l in reply.splitlines() if l.lstrip().startswith(">"))
    if len(quoted.split()) >= 12:
        return True
    return bool(GREETING.search(reply) and len(reply.split()) >= 15) or bool(SIGN_OFF.search(reply))


def last_reply(path):
    """The chat's last visible text, from the end of its transcript."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 600_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return ""
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") != "assistant" or row.get("isSidechain"):
            continue
        body = (row.get("message") or {}).get("content")
        texts = [b.get("text", "") for b in body if isinstance(b, dict) and b.get("type") == "text"] \
            if isinstance(body, list) else [body or ""]
        if any(t.strip() for t in texts):
            return "\n".join(texts)
    return ""


def due(session, rules):
    """True when this chat has not been shown this exact set in the last two hours."""
    key = hashlib.md5(str(session).encode()).hexdigest()[:16]
    path = os.path.join(STATE, f"draft-lessons-shown-{key}.json")
    now = hashlib.md5(rules.encode()).hexdigest()
    try:
        with open(path) as f:
            seen = json.load(f)
        if seen["set"] == now and time.time() - seen["ts"] < REPEAT_S:
            return False
    except (OSError, ValueError, KeyError, TypeError):
        pass
    os.makedirs(STATE, exist_ok=True)
    with open(path, "w") as f:
        json.dump({"set": now, "ts": time.time()}, f)
    return True


def prompt(payload):
    text = (payload.get("prompt") or "").strip()
    if payload.get("agent_id") or not text or text.startswith(("/", "!", "<task-notification", "<side-sessions")):
        return None
    go = bool(GO.match(text)) and len(text.split()) <= 6
    corrected = not go and holds_draft(last_reply(payload.get("transcript_path")))
    if not corrected and not asks_for_message(text):
        return None
    notes, found = [], lessons()
    rules = "\n".join(
        f"- [{', '.join(x['kinds'])}] {x['rule']}" + (f" Never write: {' | '.join(x['never'])}." if x.get("never") else "")
        for x in found[:MAX_RULES])
    if rules and due(payload.get("session_id"), rules):
        notes.append("If you write or change a message for Elliot this turn, these are his corrections to earlier drafts, "
                     "newest first, with the kind each covers. Do not repeat one:\n" + rules)
    if corrected:
        notes.append("Your last reply held a draft. If he is changing it, save what he taught you this turn, BEFORE redrafting: "
                     f"{TOOL} add --rule \"<one plain rule that would have prevented it>\" --kind <kind> "
                     "[--before-file old.txt --after-file new.txt] [--never \"<exact words he removed>\"] --said \"<his words>\". "
                     "No names or private details in the rule. A fact only he knew, or a new request, is not a lesson: skip it.")
    return "\n\n".join(notes) or None


def broken(text, found):
    body = flat(text)
    return [(p, x["rule"]) for x in found if EMAIL_KINDS & set(x["kinds"]) for p in x.get("never") or []
            if re.search(rf"(?<!\w){re.escape(flat(p))}(?!\w)", body)]


def main(payload):
    event = payload.get("hook_event_name")
    if event == "UserPromptSubmit":
        note = prompt(payload)
        return note and {"hookSpecificOutput": {"hookEventName": event, "additionalContext": "[draft-lessons]\n" + note}}
    if event == "PreToolUse" and EMAIL_TOOL.search(payload.get("tool_name") or ""):
        given = payload.get("tool_input") or {}
        text = "\n".join(str(given[k]) for k in ("subject", "body", "htmlBody", "plaintextBody") if given.get(k))
        hits = broken(text + "\n" + plain(text), lessons())
        if hits:
            why = "; ".join(f'"{p}" ({rule})' for p, rule in hits[:5])
            return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny",
                                           "permissionDecisionReason": f"Elliot already took this wording out of an earlier draft: {why} Reword it and try again."}}
    return None


if __name__ == "__main__":
    try:
        out = main(json.load(sys.stdin))
        if out:
            print(json.dumps(out))
    except Exception:
        pass
    sys.exit(0)
