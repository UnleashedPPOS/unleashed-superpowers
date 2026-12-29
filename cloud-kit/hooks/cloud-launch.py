#!/usr/bin/env python3
"""Cloud jobs really start, and none sits frozen (founder 2026-12-29).

"When you do get stuff started in the cloud, make sure it does actually get started and it doesn't
just always get paused until I need to accept some sort of thing."

PostToolUse on RemoteTrigger: keeps a ledger of one-off cloud jobs (~/.claude/state/cloud-runs.json).
  create -> booked, run -> fired, get / list_runs / get_run_log -> working, finished, failed or stuck.
PreToolUse on mcp__ccd_turn__wrap_up: denies once per job when a job this chat launched is due and
  nobody has seen it working, or it is known to have failed or to be waiting for an approval.
CLI: `cloud-launch.py --open` lists the due jobs with no good ending yet (progress-guardian's sweep).

Recurring routines are not tracked (their own schedule retries them). A hook cannot call RemoteTrigger,
so it only records what the chat's own calls returned. Allows on any error.
"""
import fcntl, json, os, re, sys, time
from datetime import datetime, timezone

TAG = "[cloud-launch]"
WRAP_UP = "mcp__ccd_turn__wrap_up"
GRACE = 180            # seconds a job gets to start before anyone asks
STALE = 45 * 60        # a "working" job not looked at for this long is worth another look in the sweep
KEEP = 14 * 86400
DONE = ("finished", "cancelled")
EVENT = re.compile(r"^\[(20\d\d-[^\]]+)\] (.*)$")
START_ERROR = re.compile(r"env\[error\]")
WORK = re.compile(r"(tool_use|tool_result|assistant\b)")


def state_file():
    return os.path.expanduser(os.environ.get("CLOUD_RUNS_STATE") or "~/.claude/state/cloud-runs.json")


def parse_time(s):
    try:
        return datetime.fromisoformat(re.sub(r"\.\d+", "", str(s)).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


def with_ledger(fn):
    """Run fn(jobs) under a lock; save when it returns True. Many chats share this file."""
    path = state_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(path) as f:
                jobs = json.load(f)
        except (OSError, ValueError):
            jobs = {}
        if fn(jobs):
            cutoff = time.time() - KEEP
            jobs = {k: v for k, v in jobs.items() if (v.get("due") or v.get("seen") or 0) > cutoff}
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w") as f:
                json.dump(jobs, f, indent=1)
            os.replace(tmp, path)


def unpack(resp):
    """(status, json body, log text) from the tool's result object, or from its printed text."""
    if isinstance(resp, dict) and "json" in resp:
        body = resp["json"]
        try:
            body = json.loads(body) if isinstance(body, str) else body
        except ValueError:
            body = {}
        return resp.get("status"), body if isinstance(body, dict) else {}, str(resp.get("summary") or "")
    if isinstance(resp, list):
        resp = "\n".join(b.get("text", "") for b in resp if isinstance(b, dict))
    text = str(resp or "")
    m = re.match(r"\s*HTTP (\d+)\s*", text)
    start = text.find("{")
    if start < 0:
        return int(m.group(1)) if m else None, {}, text
    try:
        body, end = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return int(m.group(1)) if m else None, {}, text
    return int(m.group(1)) if m else None, body if isinstance(body, dict) else {}, text[start + end:]


def read_log(text):
    """(state, note) from a condensed run log; None when it shows nothing useful."""
    events = [m.group(2) for m in map(EVENT.match, text.splitlines()) if m]
    if not events:
        return None, ""
    last = events[-1]
    if last.startswith("permission prompt"):
        return "stuck", "it stopped to ask for an approval nobody can give: " + last[:160]
    if last.startswith("result:"):
        return ("failed" if "is_error=true" in last else "finished"), last[:160]
    if START_ERROR.match(last):
        return "failed", last[:160]
    if any(WORK.match(e) for e in events):
        return "working", ""
    return "fired", ""


def from_last_run(run):
    """(state, note) from a trigger's last_run object."""
    status = str(run.get("status") or "").rsplit("_", 1)[-1]
    if status == "SUCCEEDED":
        return "finished", ""
    if status in ("FAILED", "ABANDONED"):
        return "failed", str(run.get("failure_reason") or status).replace("ROUTINE_RUN_FAILURE_REASON_", "")
    return ("fired", "") if run.get("session_id") else (None, "")


def put(job, state, note="", now=None):
    """Record what was seen. A plain "it fired" never hides a better or a worse sighting of the same run."""
    if not state or (state == "fired" and job.get("state") in ("working", "stuck", "failed", "finished")):
        return
    if state != job.get("state"):
        job.pop("asked", None)
    job.update(state=state, note=note, seen=now or time.time())


def record(payload):
    inp = payload.get("tool_input") or {}
    action = inp.get("action")
    status, body, log = unpack(payload.get("tool_response"))
    if status and status >= 300:
        return None
    now = time.time()
    trig = body.get("trigger") if isinstance(body.get("trigger"), dict) else {}
    tid = trig.get("id") or inp.get("trigger_id")

    def update(jobs):
        if action == "get_run_log":
            sid = body.get("session_id") or inp.get("session_id")
            if inp.get("cursor"):
                return False  # an older page says nothing about how the run is now
            hit = [j for j in jobs.values() if sid and j.get("run") == sid]
            state, note = read_log(log)
            for j in hit:
                put(j, state, note, now)
            return bool(hit)
        if action == "create":
            if not tid or trig.get("cron_expression"):
                return False
            jobs[tid] = {"name": str(trig.get("name") or "")[:80], "chat": payload.get("session_id"), "state": "booked",
                         "due": parse_time(trig.get("run_once_at") or trig.get("next_run_at") or "") or now, "seen": now}
            return True
        if action == "run" and tid:
            old = jobs.get(tid)
            if old and old.get("state") == "working" and old.get("run") != body.get("session_id"):
                jobs[f"{tid} {old['run']}"] = old  # both are live; one never seen working is being retried, so replace it
            if not old and trig.get("cron_expression"):
                return False
            jobs[tid] = {"name": str(trig.get("name") or (old or {}).get("name") or "")[:80],
                         "chat": payload.get("session_id"), "state": "fired", "due": now, "seen": now,
                         "run": body.get("session_id") or ""}
            return True
        job = jobs.get(tid)
        if not job:
            return False
        if action == "list_runs":
            runs = [r for r in body.get("data") or [] if isinstance(r, dict)]
            if not runs:
                return False
            job["run"] = runs[0].get("id") or job.get("run", "")
            worker = str(runs[0].get("worker_status") or "")
            if worker == "requires_action":
                put(job, "stuck", "it is waiting for an approval", now)
            else:
                put(job, "working" if worker == "running" else "fired", "", now)
            return True
        if action in ("get", "update"):
            booked = parse_time((inp.get("body") or {}).get("run_once_at") or "") if action == "update" else None
            if booked and booked > now and trig.get("enabled") is not False:
                job.update(chat=payload.get("session_id"), state="booked", due=booked, seen=now, run="", note="", asked=False)
                return True
            run = trig.get("last_run") or {}
            # another session than the one we know counts only when it fired after this launch
            since = job["seen"] if job["state"] == "booked" else job["due"]
            fresh = run.get("session_id") and (run["session_id"] == job.get("run") or
                                               (parse_time(run.get("fired_at")) or 0) >= since - 60)
            if fresh:
                if job.get("run") not in ("", None, run["session_id"]):
                    job["state"] = "fired"  # a newer run than the one we knew
                job["run"] = run["session_id"]
                put(job, *from_last_run(run), now=now)
            elif job["state"] == "booked":
                if trig.get("enabled") is False:
                    put(job, "cancelled", "", now)
                else:
                    job["due"] = parse_time(trig.get("run_once_at") or trig.get("next_run_at") or "") or job["due"]
            return True
        return False

    with_ledger(update)
    if action == "run" and trig.get("enabled") and trig.get("run_once_at") and trig.get("next_run_at"):
        return (f"{TAG} This job is still booked for {trig['next_run_at']}, so it will run a second time then. "
                f"RemoteTrigger `update` {tid} with enabled:false now; that does not stop the run you just started.")


def needs_look(job, now):
    if job.get("state") in DONE or now < (job.get("due") or 0) + GRACE:
        return False
    return job.get("state") != "working"


def gate(payload):
    """Deny reason for this wrap_up, or None. Each job is raised once per state."""
    if payload.get("agent_id"):
        return None
    now, found = time.time(), []

    def ask(jobs):
        for tid, job in jobs.items():
            if job.get("chat") == payload.get("session_id") and not job.get("asked") and needs_look(job, now):
                job["asked"] = True
                found.append(line(tid, job))
        return bool(found)

    with_ledger(ask)
    if not found:
        return None
    return (f"{TAG} Cloud jobs this chat launched have not been seen working:\n" + "\n".join(found) +
            "\nFor each: RemoteTrigger `get` (then `get_run_log` with its session_id). Not started, failed to "
            "start or waiting for an approval: fix the brief and `run` it again. Usage limit: add it to "
            "deferred-work.md. Then call wrap_up again; say in the recap which jobs are really running.")


def line(tid, job):
    return f"- {tid} | {job.get('state')} | {job.get('name')}" + (f" | {job['note']}" if job.get("note") else "")


def open_jobs():
    now, out = time.time(), []

    def read(jobs):
        for tid, job in sorted(jobs.items(), key=lambda kv: kv[1].get("due") or 0):
            if needs_look(job, now) or (job.get("state") == "working" and now - (job.get("seen") or 0) > STALE):
                out.append(line(tid, job))
        return False

    with_ledger(read)
    return out


def main():
    if "--open" in sys.argv:
        print("\n".join(open_jobs()) or "none")
        return 0
    try:
        payload = json.load(sys.stdin)
        tool, event = payload.get("tool_name"), payload.get("hook_event_name")
        if tool == "RemoteTrigger" and event == "PostToolUse":
            note = record(payload)
            if note:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))
        elif tool == WRAP_UP and event != "PostToolUse":
            reason = gate(payload)
            if reason:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                         "permissionDecisionReason": reason}}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
