---
description: "The whole ship gate, one command: Verify (repo gates, full tests, reviewers), Red-Team, Definition of Done, then Ship (merges this session's PRs when every stage is clean), then a Final Check of the live result by a fresh agent. Stops at the first stage that fails. `--no-merge` stops before merging; `--scope=<text>` overrides the inferred scope."
---

# /ship-check: Verify → Red-Team → Definition of Done → Ship → Final Check

Arguments: `$ARGUMENTS` (empty = this session's work).

1. **Read the full gate now, all of it, with the Read tool:** `skills/definition-of-done/ship-check.md`. It is in the first of these that exists: `${CLAUDE_PLUGIN_ROOT}/`, `~/.claude/`, `~/Developer/unleashed-superpowers/`. None there: STOP and say the gate file is missing; never run the gate from memory.
2. Run its five stages in order. A stage that fails stops the chain; no verdict without evidence. Stage 2 is `skills/red-team/SKILL.md`, Stage 3 is `skills/definition-of-done/SKILL.md`, Stage 5 is `skills/final-check/SKILL.md`.
3. Write each stage's result in the report file (Phase 7) as you go. **After a compaction**, read the gate file again from the stage you were on, and the report file, before you continue.

The stages live in that file, not here, because a command's text is loaded again after every compaction for the rest of the chat. Edit the gate there.
