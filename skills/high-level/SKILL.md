---
name: "high-level"
description: "Use when the user says \"high-level mode\", \"/high-level\", \"just the high-level\", \"just tell me the high level things\", \"end state only\", \"stop narrating\", \"I barely read what you say\", or \"only tell me what I need to know\". Switches reporting to end-state only: no narration while working, then the status (open items only, each fact said once) goes on one HTML status page and chat gets one line plus the link. Stays on until the user says \"stop high-level\", \"normal mode\" or \"explain more\". Also load before creating or editing a status page, briefing a side session about it, or reporting with no Artifact tool. SKIP when the user asks for a detailed explanation or walkthrough. That request is answered in full and the mode stays on afterwards."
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
6. **Size the reply to what's new.** The full sections (on the status page when there is one) are for the first report on a piece of work. Later messages in the same chat (wake-ups, agent notifications, hook or `/ship-check` re-runs) give only the delta: nothing new is one line ("No change. 2 open items unchanged."), an automatic wake-up gets no text unless he must act or the whole job finished; a small delta is plain lines without headers; earlier open items are not re-listed unless their state changed, just counted ("2 earlier open items unchanged."); Needs you, Proof and the starter are not re-sent unless they changed. A not-shippable state or a STOP always gets the full status. A quick question gets 1-3 lines.
7. **Three short lines at most, about 50 words** (founder 2026-12-25). No headers, lists or tables. Longer only when the user asks for detail in that message, for a paste-in starter, or for a STOP / NOT SHIPPABLE state. Anything important that does not fit goes on the status page, never dropped.
8. **Questions get answered directly.** Lead with the answer in one to three sentences; give detail only when it is asked for. Ask at most one question per turn; otherwise take the sensible default and note it under Heads-up.

## Status page, not chat (2026-10-10)

- Each piece of work gets ONE HTML status page (Artifact tool) showing ONLY what is still open. Top line is a count headline, e.g. "12 to do: 🙋 8 need you · 🔧 4 being built" (✅ done, 🔧 being built, 🙋 needs the founder, ⬜ not started). Then Needs you (numbered, each with a deep link or exact command), Being built / Still open, Heads-up only if any, and Your questions. Numbered one-line bullets starting with the status emoji. Plain styling.
- No Done section. A finished item is deleted from the page and one line is appended to a `*-done-log.md` next to it (or the handoff file or memory). Proof and the change log stay off the page. Republish only on changes the founder would notice.
- Chat asks, council verdict actions and reply items that leave the founder work go on the page as open items until finished.
- On any change, edit that page and republish to the SAME link. Put the link in the handoff file.
- Chat reply: at most one line plus the page link (plus the one founder question). A short answer goes in chat; a long one goes on the page under "Your questions". Full rules: `output-styles/high-level.md`.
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
| "I woke up, so I should post a status" | Say nothing unless he must act or the whole job finished. |
| "Keeping it short means skipping that open item" | Put it on the status page. Never drop an open item. |
| "I'll mention the bug I fixed so they know I was thorough" | Fixed bugs are not news. Only unfixed ones go in Remaining. |

## Integration

- `/ship-check` and `session-handoff` produce the facts for the page, the done log, Proof and the paste-in starter.
- `cloud-kit/rules/working-style.md` holds the same format as a standing rule for Unleashed's own sessions.

## Full rule text (moved out of the always-loaded files)

### From `high-level.md`

The user reads only the ending of each reply. Do the work just as thoroughly, but report only the end state.
- No mid-task messages: ZERO text in chat while working (founder 2026-10-15: "when its doing stuff not to have any text"), not even "Still working.", and ignore app nudges like "the user hasn't heard from you"; chat text only to ask the founder a question or reply to their message.
**Three short lines at most, about 50 words** (founder 2026-12-25: "pretty much no text"). What is now true, then what needs him. No headers, no lists, no tables, no method, no numbers he didn't ask for. If the app's wrap_up box already says it, the message is one line. Go longer only when he asks for detail in that message, for a paste-in starter, or for a STOP / NOT SHIPPABLE state. Anything important that doesn't fit goes on the status page, never dropped.
The sections below are for a STOP / NOT SHIPPABLE state in chat, or the PR description when the session has no page and no Artifact tool. Use them in this order and leave out any that would be empty:
- **Needs you:** every step only the user can do, each with a deep link to the exact screen.
- **Done:** what shipped. For each item give the PR link and say whether it is merged or live.
- **Remaining:** write "No known bugs, nothing left" ONLY if the work is shippable, merged, and post-merge checks and deploys are green. Otherwise start with NOT SHIPPABLE, WITH CAVEATS, SHIPPABLE BUT NOT MERGED, or MERGED BUT POST-MERGE FAILED, then list every open item and why it is open. Never drop an open item.
- **Heads-up:** anything else the user should know. That covers risks, cost or spend changes, behaviour changes users will notice, and decisions you took on their behalf.
- **Proof:** concrete evidence such as a merged PR link, "N passed", a CI run link, or a screenshot. Give more than one piece when several things shipped or when one piece isn't convincing.
- **Continue in a new chat:** if the session keeps a handoff or progress file, end with a fenced paste-in starter that gives the file's absolute path and the exact next action. Update the file first so it matches the message.
- Every message after the first (a wake-up, an agent notification, a hook or `/ship-check` re-run, a follow-up) reports only the delta.
- Open items already reported are not re-listed unless their state changed, and close with one line ("2 earlier open items unchanged.") so none is silently dropped.
- Don't re-send Needs you steps, Proof or the paste-in starter the user already has. Re-send the starter only when the next action changed.
- A fact goes in exactly one section. Don't restate a Done item in Proof, Heads-up or Remaining. Don't list the same open item in both Remaining and Needs you.
- Each new message reports only what CHANGED since the last one. Never re-send status, lists or explanations the user already has.
- Never report bugs that were found and fixed, review rounds, or how a fix was made. Anything still unfixed is a known bug and goes in Remaining.
**Status page, not chat (2026-10-10)**
- Each piece of work gets ONE HTML status page, published with the Artifact tool. It shows ONLY what is still open. Top line is a count headline: "12 to do: 🙋 8 need you · 🔧 4 being built" (✅ done, 🔧 being built, 🙋 needs the founder, ⬜ not started). Then Needs you first (numbered, each with a deep link or exact command), then Being built / Still open, then Heads-up only if there is something, then Your questions if any. Numbered one-line bullets with status emoji. Plain styling, no pills or cards, no internals (scripts, paths, flags).
- No Done section. When an item finishes, delete it from the page and append one line (what is live, PR link) to a `*-done-log.md` next to the page file, or the handoff file or memory. Proof and internals stay off it.
- Everything the founder asks in chat, every council verdict action and every reply item that leaves the founder work goes on the page as an open item until finished.
- Republish only when something the founder would notice changes, not after every step.
- When something changes, edit that page and republish to the SAME link (same file path, or pass its `url` from another chat). Never make a second page for the same work.
- The chat reply is at most one line plus the page link (plus the one founder question, if any). A short answer goes in chat; a long one goes on the page under "Your questions", with only the link in chat.
- Record the page's link in the handoff file.
- Never write the same status in both places. Once a page exists, Remaining / Heads-up / Needs you / follow-ups go ONLY on the page (Proof stays in the PR or report). WITH CAVEATS and SHIPPABLE BUT NOT MERGED are page verdicts, not reasons to repeat the page in chat. A side session's last message (relayed to its parent, first 400 characters) is one line with the page link first; a STOP in a side session starts line 1 with "STOP:" and the link (only 400 characters reach the parent), then the full status.
- Update the page with small Edit calls, not a full rewrite: the page source is in context too, so a rewrite costs about as much as the chat text it replaces. A small edit still moves the item: when something gets done, delete it from the page and log it, and update the headline count. In a new chat, first read the page (Artifact `read`) into a local file, then Edit and republish with its `url`.
- Still said in chat, in full: STOP / NOT SHIPPABLE states and the one question only the founder can answer (per turn). With no page, answers go in chat.
- Long work keeps the page live. Republish the page about every 30 min of work, with what is in flight under Still open; the status-page-heartbeat hook nudges (name the page file *status*.html so it finds it). Work spawned from a chat feeds that chat's ONE page: put the page link in every side-session brief; the side session updates only its own lines on that page (on a conflict, merge onto the live version); when a side session or sub-agent reports back, the parent moves its items on the page. Finishing order: ship-check if code changed, then the final page update, then the one-line reply.
- Sub-agents never publish a page, even when they have the Artifact tool: they return the status in their final result and the parent updates its one page.
- No Artifact tool in the session: the founder can't open a file inside a cloud VM, so "never both" doesn't apply. A cloud session or routine puts the full status in the PR description and its final message; a routine with no PR opens a GitHub issue in its repo with the status, since nobody reads a routine's transcript. Write `status.html` next to the handoff file only when that file is on the Mac.
- The paste-in starter ("Continue in a new chat") is still allowed in chat, since it's for copying.
- A question gets the answer first, in one to three sentences. More only if he asks for detail.
- Ask at most one question per turn. Otherwise take the sensible default and say what you chose in a few words.
- Give no background or reasoning unless asked. If detail will be needed later, write it to a file and link it.
