---
name: learning-loop
description: "A self-learning loop for anything done many times that can be scored: record every result, compare, test ONE change beside the old way, then keep or drop it, with a floor on sample size so luck never wins. Use on \"make it learn\", \"self-learning\", \"learning loop\", \"improve itself\", \"A/B test\", \"which version works better\", \"test this change\", \"is this actually better\", \"keep what works, drop what doesn't\", \"learn from results\", or when building outreach, prompts, pricing, ranking or any repeated job. SKIP: one-off choices, founder corrections (use /learnings), anything that happens too rarely to reach 30 results each way."
---

# Learning loop

Taken from what works in the Money Printer, where ideas compete with pretend money. Most changes that look like wins are luck: two identical versions, checked every night, are often called different. So the rules are fixed before the test, code gives the verdict, and the old way keeps running beside the new one until the new one earns its place.

Paths here are inside this plugin: `${CLAUDE_PLUGIN_ROOT}/`, or `~/.claude/` in a cloud session.

## When this fires
- A job runs again and again and each run can be given a number: a reply, a sale, a rating, a cost, a fix that held.
- Someone wants to switch to a new way because it "seems better".

## Pass 1: record
1. Choose one number that is the real goal, not a stand-in (replies, not opens). Decide when it is final, for example 7 days after sending.
2. Record every case, including failures. A missing result is left out, never scored zero.
3. Compare with something honest: the old way, and where it fits, doing nothing or picking at random.

## Pass 2: choose one change
1. List what you believe about why results are what they are. Pick the belief that matters most and has the least proof.
2. **When something loses, first ask what it could not see**: missing data, a dead feed, a wrong cost. Repair that before blaming the idea.
3. Change one thing. Two changes at once teach nothing.

## Pass 3: test it
`L="python3 skills/learning-loop/scripts/loop.py"`, one file per thing being improved, kept in that project's repo or data folder.
1. `$L start <file> --change "..." --measure "..."` fixes the rules. Add `--gain` for the smallest lead worth having.
   **Yes/no results (a reply, a sale): add `--rate` (how often it happens now) and `--see` (the gain it must not miss).** The smallest test sees only big moves: at 5 replies in 100 it would drop a new way that doubles them. `--rate 0.05 --see 0.05` asks for 645 results each way instead of 90 and finds that doubling about 8 times in 10. If that many will never come, look for a bigger change or a number that moves more; do not run a test that cannot answer.
2. For each case, `$L arm <file> --id <case>` says old or new. Nobody chooses. Use the unit that is affected as the id: the person, not the message.
3. `$L record <file> --id <case> --score <n>`. Any harm (wrong person, privacy, money): `$L harm <file> --why "..."`, and the new way stops at once.

## Pass 4: keep or drop
`$L verdict <file>`:

| It says | Do |
|---|---|
| NOT YET | Under the floor `start` printed (30 each at least). Say nothing about who is ahead. |
| KEEP TESTING | Not clear. Carry on; it looks again at two and three times the floor. |
| KEEP | Clear lead, in the older and the newer half. Make it the normal way. |
| DROP | Worse, harmful, or no clear gain by three times the floor. The old way stays. The answer says how small a gain it could have missed: write that in the lesson, not "it does not work". |

Then `$L close <file> --lesson "..."`. Dropped ideas stay on file, and `start` shows the old answer if someone tries the same thing again.

## Pass 5: check it still holds
One floor of results after a KEEP, compare them with the old way's numbers. If the lead is gone, go back and write that down. Then pick the next belief.

## Never
- A verdict from a model's opinion. An opinion is an idea to test.
- Lowering the floor, moving the goal or restarting a test because the answer was unwelcome.
- A loop that switches on sending, spending, deleting or legal wording by itself. It proposes; the founder says yes.

## Works with
`/learnings` turns a founder correction into a rule: no test needed, the founder said so. This is for questions only results can answer. `designing-ai-systems` decides where a loop belongs in a product.
