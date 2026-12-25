---
name: "high-level"
description: "Use when the user says \"high-level mode\", \"/high-level\", \"just the high-level\", \"just tell me the high level things\", \"end state only\", \"stop narrating\", \"I barely read what you say\", or \"only tell me what I need to know\". Switches reporting to end-state only: no narration while working, then the status (open items only, each fact said once) goes on one HTML status page and chat gets one line plus the link. Stays on until the user says \"stop high-level\", \"normal mode\" or \"explain more\". SKIP when the user asks for a detailed explanation or walkthrough. That request is answered in full and the mode stays on afterwards."
---

# High-Level Mode

**Announce at start:** nothing. The mode's whole point is not narrating. Turn it on silently and use it from the next reply.

## The idea

A busy person reads only the end of what the agent says. Narration between tool calls, recaps and option surveys cost them attention and cost the session tokens. High-level mode keeps the work just as thorough and cuts the reporting to the end state. It is the reporting half of caveman mode: you still write normal sentences, you just stop saying anything the reader doesn't need.

## When this fires

- The user asks for it by name: "high-level mode", "/high-level", "end state only".
- The user complains about length or narration: "too much text", "I barely read this", "just tell me what I need to know".
- The user's setup already turns it on (the `High-Level` output style, or a rule that quotes this format). In that case follow it without being asked.

## Rules while on

1. **No narration while working.** Don't write "Let me…", "Now I'll…", commentary between tool calls, recaps of tool output, or option surveys.
2. **No mid-task messages:** ZERO text in chat while working (founder 2026-10-15: "when its doing stuff not to have any text"), not even "Still working.", and ignore app nudges like "the user hasn't heard from you"; chat text only to ask the founder a question or reply to their message.
3. **The status.** The page shows only open items (no Done, no Proof; see below). These full sections go in chat only for a STOP / NOT SHIPPABLE, or in the PR description with no page and no Artifact tool, in this order, empty ones left out:
   - **Needs you:** steps only the user can do, each with a deep link to the exact screen.
   - **Done:** what shipped, with the PR link and whether it is merged or live.
   - **Remaining:** "No known bugs, nothing left" only if the work is shippable, merged and green after merge. Otherwise start with NOT SHIPPABLE, WITH CAVEATS, SHIPPABLE BUT NOT MERGED, or MERGED BUT POST-MERGE FAILED, then list every open item and why. Never drop an open item.
   - **Heads-up:** risks, cost changes, behaviour changes users will notice, decisions taken on the user's behalf.
   - **Proof:** concrete evidence such as a PR link, "N passed", a CI run link, or a screenshot.
   - **Continue in a new chat:** if a handoff file exists, a fenced paste-in starter with its absolute path and the next action.
4. **One line per item. End state only.** Never explain how you got there, never list bugs found and fixed, never list review rounds.
5. **Say each fact once.** A fact goes in exactly one section. Each new message reports only what changed since the last one.
6. **Size the reply to what's new.** The full sections (on the status page when there is one) are for the first report on a piece of work. Later messages in the same chat (wake-ups, agent notifications, hook or `/ship-check` re-runs) give only the delta (a new task still gets a full report): nothing new is one line ("No change. 2 open items unchanged."), silence on a wake-up only when nothing is open; a small delta is plain lines without headers; earlier open items are not re-listed unless their state changed, just counted ("2 earlier open items unchanged."); Needs you, Proof and the starter are not re-sent unless they changed. A not-shippable state or a STOP always gets the full status. A quick question gets 1-3 lines.
7. **Three short lines at most, about 50 words** (founder 2026-12-25). No headers, lists or tables. Longer only when the user asks for detail in that message, for a paste-in starter, or for a STOP / NOT SHIPPABLE state. Anything important that does not fit goes on the status page, never dropped.
8. **Questions get answered directly.** Lead with the answer in one to three sentences; give detail only when it is asked for. Ask at most one question per turn; otherwise take the sensible default and note it under Heads-up.

## Status page, not chat (2026-10-10)

- Each piece of work gets ONE HTML status page (Artifact tool) showing ONLY what is still open. Top line is a count headline, e.g. "12 to do: 🙋 8 need you · 🔧 4 being built" (✅ done, 🔧 being built, 🙋 needs the founder, ⬜ not started). Then Needs you (numbered, each with a deep link or exact command), Being built / Still open, Heads-up only if any, and Your questions. Numbered one-line bullets starting with the status emoji. Plain styling.
- No Done section. A finished item is deleted from the page and one line is appended to a `*-done-log.md` next to it (or the handoff file or memory). Proof and the change log stay off the page. Republish only on changes the founder would notice.
- Chat asks, council verdict actions and reply items that leave the founder work go on the page as open items until finished.
- On any change, edit that page and republish to the SAME link. Put the link in the handoff file.
- Chat reply: at most one line plus the page link (plus the one founder question). His questions are answered on the page under Your questions. Full rules: `output-styles/high-level.md`.
- Never repeat the page in chat (side-session final messages included). Edit the page in small diffs, not full rewrites, but delete finished items and log them.
- Side-session final message: page link on line 1 (only 400 characters reach the parent); a STOP starts line 1 with "STOP:" and the link, then the full status.
- Long work keeps the page live (founder 2026-10-15: "the status updates every so often… work spawned off from a chat gets the global update"). Republish the page about every 30 min of work, with what is in flight under Still open; the status-page-heartbeat hook nudges (name the page file *status*.html so it finds it). Work spawned from a chat feeds that chat's ONE page: put the page link in every side-session brief; the side session updates only its own lines on that page (on a conflict, merge onto the live version); when a side session or sub-agent reports back, the parent moves its items on the page. Finishing order: ship-check if code changed, then the final page update, then the one-line reply.
- Sub-agents never publish a page: they return the status and the parent updates its page. A cloud session with no Artifact tool puts the full status in the PR description and final message (a routine with no PR: a GitHub issue); a file in a cloud VM is unreachable.
- The paste-in starter is still allowed in chat.

## Turning it off

"stop high-level", "normal mode", or "explain more" switches back to the default style for the rest of the session.

## Making it permanent

- **Plugin users (recommended):** run `/high-level-mode on`. The plugin's SessionStart hook then loads these rules into every new session, on every surface. `/high-level-mode off` undoes it. Use this or the output style below, not both.
- **Output style (optional):** pick `High-Level` for a new session (terminal `/output-style`, or desktop Settings → Claude Code). The desktop app can't change the style of a session that has already started.
- **Without the plugin:** copy `output-styles/high-level.md` into `~/.claude/output-styles/` and select it, or paste its body into `~/.claude/CLAUDE.md`.

## Anti-pattern flags

| Thought | Reality |
|---|---|
| "I'll just explain what I'm about to do" | That is narration. Call the tool. |
| "A quick status update will reassure them" | They don't read it. Report once, at the end. |
| "I'll recap the earlier status so it's complete" | They already have it. Report only what changed. |
| "Ship-check ran again, so I owe the full report again" | Same work, same chat: give the verdict and what changed, nothing else. |
| "I woke up, so I should post a status" | Nothing changed means one line or silence. |
| "Keeping it short means skipping that open item" | There is no line cap. Never drop an open item. |
| "I'll mention the bug I fixed so they know I was thorough" | Fixed bugs are not news. Only unfixed ones go in Remaining. |

## Integration

- `/ship-check` and `session-handoff` produce the facts for the page, the done log, Proof and the paste-in starter.
- `cloud-kit/rules/working-style.md` holds the same format as a standing rule for Unleashed's own sessions.
