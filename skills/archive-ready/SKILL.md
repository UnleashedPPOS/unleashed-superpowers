---
name: archive-ready
description: "The end-of-chat audit that decides whether a chat can be archived. Re-reads every ask in the chat, hunts gaps and unknown unknowns, checks ship-check, QA and tests, merge, migrations, deploys, status page, memory and founder to-dos, fixes what it can, then ends with ONE verdict line: ARCHIVE-READY or NOT READY. Use when the founder says can this be archived, is this chat done, archive check, ready to archive, close this chat, anything left, wrap this up, and whenever the archive-ready gate hook asks for it before a final wrap-up. SKIP inside sub-agents and scheduled-task runs (the chat sweeper archives those)."
---

# Archive-ready check

Announce at start: "Running the archive check on this chat."

## Thesis

A chat is safe to archive only when nothing in it still needs anyone: every ask is done and
proven, nothing is half-shipped, and every loose end has an owner somewhere outside the chat
(status page, memory, another session). "It felt finished" is not a verdict. The check fixes what
it can before judging, so the founder hears a verdict, not a to-do list for Claude.

Founder 2026-12-06: "checks whether all of the work has been fully completed … any gaps or any
unknown unknowns … ship check … QA'd and tested … merged, migrated, deployed … if there's
anything for me to do. Then if all of that's all good, it gives us a message of go ahead".

## When this fires

- The founder asks whether a chat is done or can be archived.
- The archive-ready gate hook stops a `wrap_up` that has no question for the founder in a turn that
  changed something (edits, commits, PRs, merges, deploys, sub-agents).
- `/archive-ready`.

## Mandatory checklist

Skip the whole check, in one line, when this is a sub-agent or a scheduled-task run.

Work through every pass. Use real evidence (commands, PR state, live URLs, read-backs), never memory
of what you think happened. Batch independent checks in one message.

### Pass 1: every ask
1. Re-read every founder message in this chat, including pasted ones and earlier context in the
   compaction summary. List each distinct ask, however small.
2. Give each ask one state: DONE (with proof) · FOUNDER (only the founder can do it: what, where) ·
   OPEN (Claude can still do it) · DROPPED BY FOUNDER (quote where).
3. An ask quietly narrowed (did 3 of 5, one platform of two) is OPEN.

### Pass 2: gaps and unknown unknowns
1. For the work as a whole, write down what could still be missing that nobody asked about:
   empty / error / offline states, the phone and the web, other callers of changed code, data
   migrations for old rows, docs and READMEs, monitoring and alerts, cost or spend effects, rollback,
   other chats or jobs that depend on this, follow-ups promised in an earlier reply.
2. Check each one. Real gap that Claude can close: OPEN. Not applicable: say why in a word.
3. Look for promises: search your own replies in this chat for "I'll", "next", "later", "follow-up",
   "after", "once". Each unkept promise is OPEN.

### Pass 3: shipped means shipped
For each piece of code, config, data or content the chat produced, check the ones that apply:
1. Ship-check ran AFTER the last change and passed (or the light check, for prose-only changes).
2. Tests and QA: the repo's suite passed; UI changes have screenshots that were actually looked at.
3. Git: nothing uncommitted or unpushed in worktrees this chat used (`git status -sb`), no stray
   branches holding unmerged work, worktrees cleaned up.
4. PRs: every PR from this chat is MERGED (or deliberately closed). Open PR = OPEN, unless it waits
   on CI only and the founder's Auto-fix is watching it.
5. Migrations applied to the right project and verified with a read-back.
6. Deploys live: the deployed source matches, the URL returns 200, and the effective value is read
   back from the running system (not the saved config).
7. Secrets in the vault, never in files or chat. Scheduled jobs or routines created here are
   enabled, correct, and have a matching review routine where the rules require one.
8. Features: the final check said YES and `skills/final-check/scripts/finished.py` prints FINISHED.
   Merged but switched off is OPEN.

### Pass 4: nothing left hanging
1. Side sessions and sub-agents started from this chat have finished, and their results were checked.
2. Background jobs, wakeups, monitors and cron jobs this chat started have finished or are meant to
   keep running (say which).
3. The status page has only true open items, and the done log has the finished ones.
4. Lessons and decisions from this chat that future chats need are in memory (or the memory
   extract job will pick them up, which it does for every chat).
5. Founder to-dos: every step only the founder can take is on the status page's Needs you with a
   deep link. A founder to-do does not block archiving once it lives on a page outside this chat.

### Pass 5: fix, then judge
1. Do every OPEN item Claude can do now, in this chat, then re-check it. Only items that truly need
   the founder, CI or time may stay.
2. Verdict, as the LAST line of the reply, exactly one of:
   - `✅ ARCHIVE-READY: everything is done and checked. This chat can be archived.`
   - `✅ ARCHIVE-READY (founder to-dos on the status page): nothing left for Claude. This chat can be archived.`
   - `⛔ NOT READY: <N> open: <item>; <item>.` (each item names who it waits on)
3. On ARCHIVE-READY, file this chat in the sidebar section "Ready to archive":
   `mcp__ccd_sidebar__create_section` (it returns the existing section if the name is taken), then
   `mcp__ccd_sidebar__move_sessions` with `["self"]`. Never archive the chat yourself unless
   the founder says so in this chat.
4. Put the verdict in the `wrap_up` recap as well, so the next-step box shows it.

## Anti-pattern flags

- "Merged" said without checking deploy and the effective live value.
- "Tests pass" from a run before the last edit.
- A founder to-do that lives only in this chat's text.
- A side session's report taken as proof without checking its diff or PR.
- NOT READY items Claude could have done right now.

## Integration with other skills

- `ship-check` covers Pass 3.1–3.2. Run it first when code changed and it has not run since.
- `definition-of-done` is the ledger for one feature; this check is for the whole chat.
- `red-team` style thinking drives Pass 2.
- The High-Level output style still owns the reply format: the verdict line is the one chat line,
  the detail lives on the status page.
- The chat sweeper scheduled task archives scheduled-task runs; this skill never handles those.

## Red flags

| Thought | Reality |
|---|---|
| "The PR merged, so it's done" | Merged ≠ deployed ≠ live. Check the running system. |
| "That gap is out of scope" | Name it and its owner, or close it. Silent gaps are what this check is for. |
| "The founder can find it in the chat" | Archived chats are out of sight. Move it to the page. |
| "I'll mark it ready and fix it next time" | There is no next time in an archived chat. |
