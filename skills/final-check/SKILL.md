---
name: final-check
description: "The last look before anyone says finished: a fresh agent that did not build or review the work gets only the founder's words and the live result, uses it for real, and answers yes or no with pictures. Use after ship-check has merged and deployed, or on \"is it really on\", \"is it live\", \"does it actually work\", \"can people use it\", \"final check\", \"check it like a user would\", \"why can't I see it\", \"you said it was done\", \"merged but not on\", \"words are cut off\", \"the boxes are uneven\". Runs as /ship-check Stage 5. SKIP: docs or prose-only changes, work that is not merged yet, code review (ship-check Stages 1 to 3 do that)."
---

# Final check

Ship-check asks whether the code is right. This asks whether the founder has what they asked for. Work has passed every review and still been switched off, or had a label nobody could read. Only someone who does not know how it was built, looking at the live thing, sees that. It is short on purpose: no code, no report, no second ship-check.

Paths here are inside this plugin: `${CLAUDE_PLUGIN_ROOT}/`, or `~/.claude/` in a cloud session.

## When this fires
- `/ship-check` Stage 5, once the work is merged, migrated, deployed and switched on.
- Any time someone is about to say finished, live or done about something people use.

## Pass 1: send one outsider
Start ONE new `opus-thinker`. Not the builder, not a reviewer, never a fork of this chat. Send it this and nothing more: no PR, no diff, no report, no "it should now".

```
You are the outside check. You did not build this. Answer NO until you have seen proof.
What the founder asked for, word for word: <paste>
Where it is live: <address, or how to open or run it>   Test account: <vault name or saved sign-in file, if any>
Read <full path>/skills/final-check/SKILL.md, Pass 2 and Pass 3, and do them. Do not read the code, the PR or any report.
Never press anything that sends, spends or deletes for real.
```

## Pass 2: use it
1. List every separate thing the founder asked for. Each one gets its own yes or no.
2. **Screens.** Start where a real person starts, not at a deep link nobody has. For each ask:
   `node skills/final-check/scripts/look.js <address> <folder> --see "<words that prove it is there>" --tap "<button>" --then "<what must appear>"`
   It looks at phone and desktop width and reports what is missing, cut off, uneven, broken, slow or dead. Sign in with `--login <saved sign-in file>`. It needs Playwright, from the project or installed on the machine.
3. **Open every picture it saved.** The script cannot judge sense. In five seconds, is it clear what this is and what to do next? Is anything ugly, cramped, confusing or in the wrong place?
4. **No screen** (a job, a message, a command): run the real thing against the live system with test data and read the result back where it lands.
5. **Is it on?** Seen working as an ordinary user, not an admin or a preview. A merged PR, a saved setting or a 200 is not proof.

6. **Buttons that act** (send, pay, book, submit, confirm, save, delete and the like) are refused without `--test-data`, by the name you give and by the name on the button found. Use that only with a test account.

## Pass 3: answer
```
VERDICT: YES | NO | NOT RUN (why)
1. <ask, their words>: yes/no. <what I saw, picture or output>
Fix: <what goes wrong, for whom>      (one line each; none is a fine answer)
```
- One no makes the whole verdict NO.
- A `look.js` finding is a no, unless the picture shows a reader would not mind. Then write why after `accepted:`.
- Cannot say who is hurt and how? Leave it out. No taste notes, no new features.
- Cannot open it (no sign-in, no browser, no agent allowed): NOT RUN, with the reason. That is not a yes.

## Pass 4: close it
1. NO: fix, ship the fix, then send the same outsider back to the failed lines only.
2. YES: fill the seven `## Finished` lines and run `python3 skills/final-check/scripts/finished.py <file>`. The format is at the top of that script; what counts as finished is `skills/definition-of-done/SKILL.md` section 8.
3. Say finished only on exit 0. Exit 2 means one founder yes is left (legal wording, sending, spending, deleting): put that on Needs you. The outsider still checks everything up to that point, on a preview or a dry run.

## Limits
- `look.js` reads web pages. For a phone app, check its web build, and look at simulator or device pictures by eye for the rest.
- It does not see words cut off inside pictures or canvas, or colours that are hard to read. Your eyes do.
- `finished.py` reads what was written. It catches missing proof and proof that says the opposite (a flag at 0, a pull request still open, blockers left, a page answering 500, a look at another site or at a copy on this computer), not a lie. If it refuses an honest line, write the line more plainly.

## Works with
`definition-of-done` owns what finished means. `red-team` attacks claims before the merge; this looks at the result after it. `archive-ready` asks for this verdict before a chat is closed.
