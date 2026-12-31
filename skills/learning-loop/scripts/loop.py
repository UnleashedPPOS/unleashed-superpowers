#!/usr/bin/env python3
"""Record, compare, test one change, keep or drop. One file per thing being improved (JSON lines, append only).

  loop.py start FILE --change "one sentence" --measure "reply within 7 days (1 or 0)" [--lower-is-better] [--gain 0]
                     [--rate 0.05 --see 0.05] [--floor 30]
  loop.py arm FILE --id CASE              -> old | new : which way to handle this case
  loop.py record FILE --id CASE --score N
  loop.py harm FILE --why "..."           a safety, privacy or money harm from the new way: drops it at once
  loop.py verdict FILE                    NOT YET | KEEP TESTING | KEEP | DROP
  loop.py close FILE --lesson "..." [--stop "why it ends without a verdict"]
  loop.py history FILE

The rules are fixed at `start` and cannot be edited. The case id decides the arm, so nobody can hand the easy cases to
the new way. Results are judged only when both arms reach 1x, 2x and 3x the floor, so looking every day changes nothing.
KEEP needs: a lead of at least --gain, unlikely to be luck (z 2.58), and ahead in the older and the newer half.
No clear lead by 3x the floor is a DROP: a change has to earn its place. The floor cannot go under 30 per arm.

A small test only sees a big gain. 30 per arm (90 at most) spots a move of about half the usual spread of the scores;
from 5 replies in 100 it would drop a new way that doubles them. For a yes/no result give `--rate`, how often it happens
now, and `--see`, the gain it must not miss (0.05 = 5 more in 100): `start` then sets a floor that finds such a gain
4 times in 5.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time

FLOOR = 30
Z = 2.58
LOOKS = 3
POWER_Z = 0.84  # finds a real gain of the size asked for 4 times in 5


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write(path, row):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({**row, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")


def current(rows):
    """(start row, rows since) of the open test, or (None, [])."""
    for i in range(len(rows) - 1, -1, -1):
        if rows[i]["type"] == "close":
            break
        if rows[i]["type"] == "start":
            return rows[i], rows[i + 1:]
    return None, []


def arm_of(test, case):
    return "new" if hashlib.sha256(f"{test['test']}|{case}".encode()).digest()[0] % 2 else "old"


def mean(xs):
    return sum(xs) / len(xs)


def lead(old, new):
    """(new minus old, z). No spread at all and a gap is as clear as it gets."""
    gap = mean(new) - mean(old)
    var = sum(sum((x - mean(a)) ** 2 for x in a) / (len(a) - 1) / len(a) for a in (old, new))
    if var < 1e-18:
        return gap, (0.0 if abs(gap) < 1e-12 else math.copysign(math.inf, gap))
    return gap, gap / math.sqrt(var)


def spread(rate, gain):
    """Variance of (new minus old) for one yes/no result each way."""
    return rate * (1 - rate) + (rate + gain) * (1 - rate - gain)


def floor_for(rate, see, least=0.0):
    """Results per arm at the first look, so that a move of `see` (minus for fewer) is found by the last one."""
    size = abs(see)
    each = spread(rate, see) * max((Z + POWER_Z) / size, POWER_Z / (size - least)) ** 2
    return max(FLOOR, math.ceil(each / LOOKS))


def smallest_gain(rate, floor, sign=1, least=0.0):
    """The smallest move a test of this size finds 4 times in 5, or None if it can find none."""
    room = 1 - rate if sign > 0 else rate
    for step in range(1, 1000):
        size = room * step / 1000
        if size > least and floor_for(rate, sign * size, least) <= floor:
            return size
    return None


def verdict(test, rows):
    """-> (word, why). Pure: same rows, same answer."""
    harm = next((r for r in rows if r["type"] == "harm"), None)
    if harm:
        return "DROP", f"it did harm: {harm['why']}"
    sign = -1 if test["lower_is_better"] else 1
    arms = {a: [sign * r["score"] for r in rows if r["type"] == "result" and r["arm"] == a] for a in ("old", "new")}
    floor, n = test["floor"], min(len(arms["old"]), len(arms["new"]))
    if n < floor:
        return "NOT YET", f"{len(arms['old'])} old and {len(arms['new'])} new results; each needs {floor}. Any lead now means nothing."
    looks = min(n // floor, LOOKS)
    for k in range(1, looks + 1):
        old, new = arms["old"][:k * floor], arms["new"][:k * floor]
        gap, z = lead(old, new)
        half = len(new) // 2
        halves = [mean(new[:half]) - mean(old[:half]), mean(new[half:]) - mean(old[half:])]
        facts = f"old {sign * mean(old):.3g}, new {sign * mean(new):.3g}, from {len(old)} each"
        if z >= Z and gap >= test["gain"] and min(halves) > 0:
            return "KEEP", facts
        if z <= -Z:
            return "DROP", f"the new way is worse: {facts}"
    if looks == LOOKS:
        blind = (Z + POWER_Z) * abs(gap / z) if z and math.isfinite(z) else 0
        size = f" This test could not see a smaller gain than about {blind:.2g}." if blind else ""
        return "DROP", f"no clear gain after {LOOKS * floor} each, so the old way stays: {facts}.{size}"
    return "KEEP TESTING", f"not clear yet: {facts}. Next look at {(looks + 1) * floor} each."


def fail(msg):
    print(f"Refused: {msg}", file=sys.stderr)
    return 2


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    cmds = {c: sub.add_parser(c) for c in ("start", "arm", "record", "harm", "verdict", "close", "history")}
    for c in cmds.values():
        c.add_argument("file")
    cmds["start"].add_argument("--change", required=True)
    cmds["start"].add_argument("--measure", required=True)
    cmds["start"].add_argument("--lower-is-better", action="store_true")
    cmds["start"].add_argument("--floor", type=int)
    cmds["start"].add_argument("--gain", type=float, default=0.0)
    cmds["start"].add_argument("--rate", type=float, help="yes/no result: how often it happens now, 0.05 for 5 in 100")
    cmds["start"].add_argument("--see", type=float, help="the gain the test must not miss, in the same terms as --rate")
    for c in ("arm", "record"):
        cmds[c].add_argument("--id", required=True)
    cmds["record"].add_argument("--score", type=float, required=True)
    cmds["harm"].add_argument("--why", required=True)
    cmds["close"].add_argument("--lesson", required=True)
    cmds["close"].add_argument("--stop")
    a = p.parse_args(argv)

    rows = read(a.file)
    test, since = current(rows)
    if a.cmd == "history":
        for r in rows:
            if r["type"] == "close":
                print(f"{r['at'][:10]} {r['verdict']}: {r['change']} ({r['why']}) Lesson: {r['lesson']}")
        return 0
    if a.cmd == "start":
        if test:
            return fail(f"one change at a time. Still testing: {test['change']}")
        if a.floor is not None and a.floor < FLOOR:
            return fail(f"the floor is {FLOOR} results per arm")
        if not math.isfinite(a.gain) or a.gain < 0:
            return fail("--gain must be 0 or more")
        floor, sign = a.floor or FLOOR, -1 if a.lower_is_better else 1
        if a.see is not None and a.rate is None:
            return fail("--see needs --rate, how often it happens now")
        if a.rate is None:
            size = (f"Up to {LOOKS * floor} results each way. That only sees a big gain, about {(Z + POWER_Z) * math.sqrt(2 / LOOKS / floor):.1g} "
                    "of the usual spread of the scores. For a yes/no result, start again with --rate and --see to size it.")
        else:
            if not 0 < a.rate < 1:
                return fail("--rate must be between 0 and 1, 0.05 for 5 in 100")
            if a.see is not None:
                if not a.see > a.gain:
                    return fail("--see must be more than --gain")
                if not 0 <= a.rate + sign * a.see <= 1:
                    return fail("--rate and --see together go past 0 or 100%")
                need = floor_for(a.rate, sign * a.see, a.gain)
                if a.floor is not None and a.floor < need:
                    return fail(f"to see that gain the floor must be {need} per arm; leave --floor out to use it")
                floor = max(need, floor)
            seen = a.see if a.see is not None else smallest_gain(a.rate, floor, sign, a.gain)
            size = f"Up to {LOOKS * floor} results each way. " + (
                f"That finds a move from {a.rate * 100:.3g}% to {(a.rate + sign * seen) * 100:.3g}% 4 times in 5; a smaller gain will probably be dropped."
                if seen else "That is too few to see any gain from here. Start again with --see.")
        tried = [r for r in rows if r["type"] == "close" and r["change"].strip().lower() == a.change.strip().lower()]
        write(a.file, {"type": "start", "test": 1 + sum(r["type"] == "start" for r in rows), "change": a.change, "measure": a.measure,
                       "lower_is_better": a.lower_is_better, "floor": floor, "gain": a.gain})
        print(f"Testing: {a.change}\n{size}" + (f"\nTried before: {tried[-1]['verdict']}. {tried[-1]['lesson']}" if tried else ""))
        return 0
    if not test:
        return fail("no test is open in this file")
    if a.cmd == "arm":
        print(arm_of(test, a.id))
    elif a.cmd == "record":
        if not math.isfinite(a.score):
            return fail("the score must be a real number; a missing result is not a zero, leave it out")
        if any(r["type"] == "result" and r["id"] == a.id for r in since):
            return fail(f"{a.id} is already recorded")
        write(a.file, {"type": "result", "id": a.id, "arm": arm_of(test, a.id), "score": a.score})
    elif a.cmd == "harm":
        write(a.file, {"type": "harm", "why": a.why})
        print("DROP: switch the new way off now.")
    else:
        word, why = verdict(test, since)
        if a.cmd == "verdict":
            print(f"{word}: {why}")
            return 0
        if word not in ("KEEP", "DROP"):
            if not a.stop:
                return fail(f"no verdict yet ({word}). Keep recording, or give --stop with the reason; the old way stays")
            word, why = "STOPPED", a.stop
        write(a.file, {"type": "close", "verdict": word, "why": why, "change": test["change"], "lesson": a.lesson})
        print(f"{word}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
