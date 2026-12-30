#!/usr/bin/env python3
"""Joins the Crew page to the crew: carries out the buttons, then sends the register and proofs.

Needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (run under `vault run`) and CREW_OWNER_ID.
Buttons: try (run the four tests now), pause, resume, back (to the last good version).
`--transcripts <folder>` reads Claude Code chats for "last used"; without it, last used is Not known."""
import argparse, json, os, re, sys, urllib.parse, urllib.request

import daily, prove
from common import CREW, ROOT, load, now, save

PAUSED = os.path.join(CREW, "paused.json")
LOCAL_PAUSED = os.path.expanduser("~/.claude/crew/paused.json")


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


def carry_out(request, entry, paused, pins, prover=prove.main):
    """(state, note) for one button press. `paused` and `pins` are changed in place."""
    action = request["action"]
    if not entry:
        return "failed", "That skill is no longer in the register"
    if action in ("pause", "resume"):
        paused.discard(entry["id"])
        if action == "pause":
            paused.add(entry["id"])
        return "done", "Paused" if action == "pause" else "Back on"
    if action == "back":
        pin = pins["packs"].get(entry["pack"])
        if not pin or not pin.get("previous"):
            return "failed", "There is no earlier good version"
        daily.back(pin)
        return "done", f"Pinned to {pin['current']['ref']}. It changes on the next install"
    if action == "try":
        code = prover([entry["id"]])
        return ("done", "Tested") if code in (0, 1) else ("failed", "It could not be tested from here")
    return "failed", "Unknown button"


def rows(register, proofs, paused, pins, brain_now, used, owner):
    out = []
    for i, e in enumerate(register["entries"]):
        pin = pins["packs"].get(e["pack"]) or {}
        out.append({"id": e["id"], "user_id": owner, "kind": e["kind"], "pack": e["pack"], "name": e["name"], "does": e["does"],
                    "maker": e["maker"], "ours": e["ours"], "licence": e["licence"], "version": e["version"],
                    "pack_version": e["pack_version"], "touches": e["touches"], "brain_now": brain_now,
                    "proof": proofs.get(e["id"]), "paused": e["id"] in paused,
                    "last_used_at": used.get(e["id"]) or used.get(e["name"]),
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
    paused, pins = set(load(PAUSED, [])), load(daily.PINS)
    brain = prove.brain_of(a.model)   # first, so a failure here happens before any button is carried out
    done = []
    for req in rest("GET", f"unity_crew_requests?state=eq.asked&user_id=eq.{owner}&order=created_at"):
        try:
            state, note = carry_out(req, by_id.get(req["crew_id"]), paused, pins)
        except Exception as e:
            state, note = "failed", f"Something went wrong ({type(e).__name__})"
        done.append((req["id"], state, note))
    save(PAUSED, sorted(paused))
    save(LOCAL_PAUSED, sorted(paused))
    save(daily.PINS, pins)
    sending = rows(register, load(os.path.join(CREW, "proofs.json"), {}), paused, pins, brain,
                   last_used(a.transcripts), owner)
    if not a.transcripts:      # never wipe a "last used" another machine wrote
        for r in sending:
            r.pop("last_used_at")
    rest("POST", "unity_crew?on_conflict=id", sending, "resolution=merge-duplicates")
    if sending:     # anything no longer in the register leaves the page, rather than keep an old "Works"
        oldest = urllib.parse.quote(min(r["updated_at"] for r in sending))
        rest("DELETE", f"unity_crew?user_id=eq.{owner}&updated_at=lt.{oldest}")
    # Answered only after the page has the new facts, so nothing shows done before it is true.
    for rid, state, note in done:
        rest("PATCH", f"unity_crew_requests?id=eq.{rid}", {"state": state, "note": note, "done_at": now().isoformat()})
    print(f"Sent {len(sending)} entries, answered {len(done)} requests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
