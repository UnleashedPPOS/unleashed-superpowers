#!/usr/bin/env python3
"""Joins the Crew page to the crew: carries out the buttons, then sends the register and proofs.

Needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (run under `vault run`) and CREW_OWNER_ID.
Buttons: try (run the four tests now), pause, resume, back (to the last good version).
`--transcripts <folder>` reads Claude Code chats for "last used"; without it, last used is Not known."""
import argparse, json, os, re, sys, urllib.parse, urllib.request

from datetime import datetime

import daily, prove
from common import CREW, ROOT, load, now, save

LOCAL_PAUSED = os.path.expanduser("~/.claude/crew/paused.json")
PAUSABLE = ("skill", "command")     # what Claude calls through the Skill tool, so the hook can stop it


def rest(method, path, body=None, prefer=None):
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "Accept-Profile": "chief", "Content-Profile": "chief"}
    if prefer:
        headers["Prefer"] = prefer
    req = urllib.request.Request(f"{os.environ['SUPABASE_URL']}/rest/v1/{path}", method=method, headers=headers,
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else []


def last_used(folder):
    """{skill id or bare name: newest time it was called}, from chat transcripts."""
    seen = {}
    for base, _, names in os.walk(folder or ""):
        for n in names:
            if not n.endswith(".jsonl"):
                continue
            with open(os.path.join(base, n), encoding="utf-8", errors="replace") as f:
                for line in f:
                    if '"Skill"' not in line:
                        continue
                    try:
                        row = json.loads(line)
                        for c in row["message"]["content"]:
                            if c.get("type") == "tool_use" and c.get("name") == "Skill":
                                name, at = c["input"]["skill"], row["timestamp"]
                                seen[name] = max(at, seen.get(name, ""))
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
    return seen


def when(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() if stamp else 0.0


def newest_proofs(mine, page):
    """For each entry, whichever proof is newer: this checkout's or the one already on the page."""
    out = dict(mine)
    for i, proof in page.items():
        if proof and when(proof.get("at")) > when((out.get(i) or {}).get("at")):
            out[i] = proof
    return out


def called_name(skill_id):
    """What Claude calls it by: a command is called as pack:name."""
    return skill_id.replace(":command:", ":", 1)


def carry_out(request, entry, paused, pins, prover=prove.main, twins=()):
    """(state, note) for one button press. `paused` and `pins` are changed in place.
    `twins` are other entries called by the same name: one cannot be stopped without the other."""
    action = request["action"]
    if not entry:
        return "failed", "That skill is no longer in the register"
    if action in ("pause", "resume"):
        if entry["kind"] not in PAUSABLE:
            return "failed", "Only skills and commands can be paused"
        ids = {entry["id"], *twins}
        if action == "resume":
            paused -= ids
            return "done", "Back on. Each computer follows at its next sync"
        paused |= ids
        # The hook sees what Claude calls, not what a person types.
        typed = " for Claude; typing it yourself still runs it" if any(":command:" in i for i in ids) else ""
        return "done", f"Paused{typed}. Each computer follows at its next sync"
    if action == "back":
        pin = pins["packs"].get(entry["pack"])
        # The pin is saved before the page hears of it, so a request can come round again already carried out.
        again = pin and not pin.get("previous") and request.get("id") and pin.get("back_request") == request["id"]
        if not again:
            if not pin or not pin.get("previous"):
                return "failed", "There is no earlier good version"
            daily.back(pin)
            pin["back_request"] = request.get("id")
        return "done", f"Pinned to {pin['current']['ref']}. It changes on the next install"
    if action == "try":
        code = prover([entry["id"]])
        return ("done", "Tested") if code in (0, 1) else ("failed", "It could not be tested from here")
    return "failed", "Unknown button"


def used_at(entry, used):
    """The newest call of a skill or command, by full or bare name. Nothing else is called this way."""
    if entry["kind"] not in PAUSABLE:
        return None
    return max(used.get(called_name(entry["id"])), used.get(entry["name"]), key=when)


def rows(register, proofs, pins, brain_now, used, owner):
    """The facts about each entry. `paused` is left out on purpose: only a button press writes it."""
    out = []
    for i, e in enumerate(register["entries"]):
        pin = pins["packs"].get(e["pack"]) or {}
        out.append({"id": e["id"], "user_id": owner, "kind": e["kind"], "pack": e["pack"], "name": e["name"], "does": e["does"],
                    "maker": e["maker"], "ours": e["ours"], "licence": e["licence"], "version": e["version"],
                    "pack_version": e["pack_version"], "touches": e["touches"], "brain_now": brain_now,
                    "proof": proofs.get(e["id"]),
                    "last_used_at": used_at(e, used),
                    "can_go_back": bool(pin.get("previous")), "sort": i, "updated_at": now().isoformat()})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--transcripts")
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args(argv)
    missing = [k for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "CREW_OWNER_ID") if not os.environ.get(k)]
    if missing:
        print("Not set: " + ", ".join(missing))
        return 2
    owner = os.environ["CREW_OWNER_ID"]
    if not re.fullmatch(r"[0-9a-f-]{36}", owner):
        print("CREW_OWNER_ID is not a user id")
        return 2
    register = load(os.path.join(CREW, "register.json"))
    by_id = {e["id"]: e for e in register["entries"]}
    def on_page():
        return {r["id"]: r for r in rest("GET", f"unity_crew?user_id=eq.{owner}&select=id,paused,proof,last_used_at")}

    named = {}      # {what Claude calls: every entry that goes by it}
    for e in register["entries"]:
        if e["kind"] in PAUSABLE:
            named.setdefault(called_name(e["id"]), []).append(e["id"])
    paused, pins = {i for i, r in on_page().items() if r["paused"]}, load(daily.PINS)
    brain = prove.brain_of(a.model)   # first, so a failure here happens before any button is carried out
    done, pressed = [], {}
    for req in rest("GET", f"unity_crew_requests?state=eq.asked&user_id=eq.{owner}&order=created_at"):
        entry, twins = by_id.get(req["crew_id"]), named.get(called_name(req["crew_id"]), [])
        try:
            state, note = carry_out(req, entry, paused, pins, twins=twins)
        except Exception as e:
            state, note = "failed", f"Something went wrong ({type(e).__name__})"
        if state == "done" and req["action"] in ("pause", "resume"):
            pressed.update(dict.fromkeys({entry["id"], *twins}, req["action"] == "pause"))
        done.append((req["id"], state, note))
    save(daily.PINS, pins)
    page = on_page()    # read again: a test can take many minutes, and other machines write meanwhile
    proofs = newest_proofs(load(os.path.join(CREW, "proofs.json"), {}), {i: r.get("proof") for i, r in page.items()})
    sending = rows(register, proofs, pins, brain, last_used(a.transcripts), owner)
    for r in sending:           # never wipe, or wind back, a "last used" another machine wrote
        r["last_used_at"] = max(r["last_used_at"], (page.get(r["id"]) or {}).get("last_used_at"), key=when)
    rest("POST", "unity_crew?on_conflict=id", sending, "resolution=merge-duplicates")
    for i, flag in pressed.items():
        rest("PATCH", f"unity_crew?user_id=eq.{owner}&id=eq.{urllib.parse.quote(i)}", {"paused": flag})
    # This computer's list is what the page says now, never what this checkout remembers.
    save(LOCAL_PAUSED, sorted(i for i, r in on_page().items() if r["paused"]))
    if sending:     # anything no longer in the register leaves the page, rather than keep an old "Works"
        oldest = urllib.parse.quote(min(r["updated_at"] for r in sending))
        rest("DELETE", f"unity_crew?user_id=eq.{owner}&paused=is.false&updated_at=lt.{oldest}")
    # Answered only after the page has the new facts, so nothing shows done before it is true.
    for rid, state, note in done:
        rest("PATCH", f"unity_crew_requests?id=eq.{rid}", {"state": state, "note": note, "done_at": now().isoformat()})
    print(f"Sent {len(sending)} entries, answered {len(done)} requests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
