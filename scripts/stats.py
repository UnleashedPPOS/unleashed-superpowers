#!/usr/bin/env python3
"""Our own statistics from Claude Code session records: right first time, cost, time.

  python3 scripts/stats.py [--days 30] [--root ~/.claude/projects] [--json]

A "request" is one prompt you typed (or one scheduled run) and everything until the next one.
Right first time = the request was not followed by a correction or interrupted. It is read from the
words of your next message, so it is an estimate, and silence is not proof.
Cost = token counts in the records at list prices (not a bill). Time = the gaps between records while
a request was being worked on, each gap capped at 5 minutes so idle time isn't counted.
Prints counts only, never message text. Standard library only, no network.
"""
import argparse, glob, json, os, re, sys, time
from datetime import datetime

# $ per million tokens: (input, output, cache read). Cache writes: 1.25x input (5 min), 2x (1 hour).
# List prices as of 2026-12-10. A model not listed is reported as unpriced, never guessed.
PRICES = {
    "claude-fable-5-2": (8, 40, .20), "claude-fable-5-1": (10, 50, .25), "claude-fable-5": (10, 50, 1),
    "claude-opus-5-6": (4, 20, .20), "claude-opus-5-5": (4, 20, .20), "claude-opus-5": (5, 25, .50),
    "claude-opus-4-8": (5, 25, .50), "claude-opus-4-7": (5, 25, .50), "claude-opus-4-6": (5, 25, .50),
    "claude-sonnet-5-6": (2, 10, .10), "claude-sonnet-5-5": (2, 10, .10), "claude-sonnet-5": (2, 10, .20),
    "claude-sonnet-4-6": (3, 15, .30), "claude-haiku-5-5": (.10, .50, .01), "claude-haiku-4-5": (1, 5, .10),
}
IDLE_CAP = 300
CORRECTION = re.compile(
    r"^\W*(no\b(?![ -](?:problem|worries|rush|need))|nope\b|wrong\b|stop\b|undo\b|revert\b)"
    r"|\b(that'?s (wrong|not (right|it|what))|not what i|still (not|broken|wrong|failing|doesn'?t|the same)"
    r"|you (didn'?t|did not|forgot|missed|ignored|broke)|i (already )?(told|asked) you|i (already )?said"
    r"|(doesn'?t|does not|didn'?t|isn'?t) work(ing)?|why (did|are|have) you)\b", re.I)
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)


def when(entry):
    try:
        return datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, AttributeError):
        return None


def prompt_of(entry):
    """The text of a request (typed or scheduled), "" for an interrupt, None for anything else."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary") or entry.get("isSidechain"):
        return None
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        blocks = [b for b in content if isinstance(b, dict)]
        if any(b.get("type") == "tool_result" for b in blocks):
            return None
        content = " ".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    if not isinstance(content, str):
        return None
    text = REMINDER.sub("", content).strip()
    if text.startswith("[Request interrupted"):
        return ""
    origin = entry.get("origin") if isinstance(entry.get("origin"), dict) else {}
    if origin.get("subkind") == "scheduled-trigger":
        return text or None
    if origin.get("kind") not in (None, "human") or text.startswith(("<task-notification", "<local-command")):
        return None
    return text or None


def read(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                yield entry


def cost(model, u):
    """List-price dollars for one reply's usage, or None if the model has no listed price."""
    name = re.sub(r"\[.*?\]|-\d{8}$", "", model or "")
    if name not in PRICES:
        return None
    inp, out, hit = PRICES[name]
    fresh, read_, written = (u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    hour = (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    if name == "claude-haiku-5-5" and fresh + read_ + written > 100_000:
        inp, out, hit = .50, 2.50, .05
    return (fresh * inp + read_ * hit + (written - hour) * inp * 1.25 + hour * inp * 2
            + (u.get("output_tokens") or 0) * out) / 1e6


def collect(root, since=0):
    replies, requests, sessions = {}, [], set()
    seen_prompts = set()
    for path in sorted(glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True)):
        sub = os.sep + "subagents" + os.sep in path
        current, last = None, None
        for e in read(path):
            t = when(e)
            msg = e.get("message") if isinstance(e.get("message"), dict) else {}
            if e.get("type") == "assistant" and msg.get("usage") and msg.get("model") != "<synthetic>" \
                    and (t is None or t >= since):
                # one reply is written as several records, and resumed chats copy them: count each id once
                key = msg.get("id") or e.get("uuid")
                old = replies.get(key)
                if not old or (msg["usage"].get("output_tokens") or 0) >= (old[1].get("output_tokens") or 0):
                    replies[key] = (msg.get("model"), msg["usage"])
            if sub or t is None:
                continue
            text = prompt_of(e)
            if text == "":
                if current:
                    current["corrected"] = True
                continue
            if text is not None:
                if current:
                    current["followed"] = True
                    if CORRECTION.search(text[:300]):
                        current["corrected"] = True
                uid = e.get("uuid") or (path, t)
                current, last = None, t
                if uid not in seen_prompts and t >= since:
                    seen_prompts.add(uid)
                    current = {"seconds": 0.0, "corrected": False, "followed": False}
                    requests.append(current)
                    sessions.add(path)
            elif current and e.get("type") in ("user", "assistant"):
                # a background notification starts work after a wait: don't count the wait
                if not isinstance(e.get("origin"), dict):
                    current["seconds"] += min(max(t - last, 0), IDLE_CAP)
                last = t
    return requests, replies, len(sessions)


def summarise(requests, replies, sessions):
    models, unpriced = {}, set()
    for model, usage in replies.values():
        m = models.setdefault(model, {"replies": 0, "tokens": 0, "dollars": 0.0})
        m["replies"] += 1
        m["tokens"] += sum(usage.get(k) or 0 for k in ("input_tokens", "output_tokens",
                                                       "cache_read_input_tokens", "cache_creation_input_tokens"))
        d = cost(model, usage)
        if d is None:
            unpriced.add(model)
        else:
            m["dollars"] += d
    times = sorted(r["seconds"] for r in requests)
    n = len(times)
    return {"sessions": sessions, "requests": n,
            "right_first_time": sum(not r["corrected"] for r in requests),
            "no_follow_up": sum(not r["corrected"] and not r["followed"] for r in requests),
            "dollars": round(sum(m["dollars"] for m in models.values()), 2),
            "minutes_total": round(sum(times) / 60, 1),
            "minutes_typical": round((times[(n - 1) // 2] + times[n // 2]) / 120, 1) if n else 0,
            "models": models, "unpriced": sorted(unpriced)}


def report(s, days):
    if not s["requests"] and not s["models"]:
        return f"No session records found for the last {days} days."
    n = s["requests"]
    lines = [f"# Last {days} days", "",
             f"{n} request{'s' * (n != 1)} in {s['sessions']} chat{'s' * (s['sessions'] != 1)}."]
    if n:
        lines += [f"Right first time: {s['right_first_time']} of {n} ({100 * s['right_first_time'] // n}%) were not corrected or "
                  f"interrupted. {s['no_follow_up']} of those had no reply from you, so they are unproven.",
                  f"Time: {s['minutes_total']} minutes of work, {s['minutes_typical']} for a typical request."]
    lines += [f"Cost: about ${s['dollars']:.2f} at list prices" +
              (f", about ${s['dollars'] / n:.2f} per request." if n else "."), "", "By model:"]
    lines += [f"- {name}: ${m['dollars']:.2f}, {m['tokens']:,} tokens, {m['replies']} replies"
              for name, m in sorted(s["models"].items(), key=lambda kv: -kv[1]["dollars"])]
    if s["unpriced"]:
        lines.append(f"Not priced (not in the price list, so left out of the total): {', '.join(s['unpriced'])}.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    s = summarise(*collect(a.root, time.time() - a.days * 86400))
    print(json.dumps(s) if a.json else report(s, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
