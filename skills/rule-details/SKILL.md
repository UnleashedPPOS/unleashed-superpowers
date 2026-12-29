---
name: rule-details
description: "Full wording, dates, reasons and procedures behind the short always-loaded rules for working style, git, test accounts and sharing setup changes. Use when a short rule is unclear or disputed, before shipping a change to how Claude works (rule, hook, skill, command, output style), before creating or resetting a test account, or when the words release steps, test accounts, share the setup or why is this rule here come up."
---

# Rule details

The short rules in `~/.claude/rules/` are in force on their own. This skill holds what was moved out of them, word for word.

## When this fires
- A short rule needs its reason, date or exact procedure.
- Shipping a setup change (see the share-setup section) or touching test accounts.

## Full rule text (moved out of the always-loaded files)

### From `git-workflow.md`

- Auto-commit without asking when the founder's intent is clear, the change is coherent and self-contained, no secrets ✓ or large binaries are involved, and tests/build pass. Commit small and often. (Overrides the default "never commit unless asked".)
- PRs: read the full commit history and `git diff <base>...HEAD`, write a full summary with a test plan, push with `-u`.

### From `share-setup.md`

**Share every setup change through unleashed-superpowers (2026-10-02)**
Founder: other people should be able to have the same setup, "and the same goes for any and all things we do to our setup".
- A session that changes how Claude works (rule, hook, skill, command, output style, correction check, or a fix to one) ships a shareable copy to `UnleashedPPOS/unleashed-superpowers` in the same job: skills → `skills/<name>/SKILL.md`, commands → `commands/`, output styles → `output-styles/`, rules → `cloud-kit/rules/`, hooks → `cloud-kit/hooks/`, corrections → `cloud-kit/hooks/corrections.json` (via `/learnings`).
- Then `bash scripts/build-cloud-manifest.sh`, bump `.claude-plugin/plugin.json` and `marketplace.json`, add a README line, run `claude plugin validate .`, open a PR, /ship-check, merge.
- Strip anything personal first: secrets, phone numbers, customer names, private hosts, vault key names. Rules that only fit Unleashed's own infrastructure stay in `~/.claude/rules/`.

### From `test-accounts.md`

**Test accounts and fixtures: reuse, never recreate (HARD RULE, 2026-11-06)**
Founder: "they should just be stored somewhere so that we can just use them whenever we need them."
- Credentials live in the vault as `TEST_<PROJECT>_<ROLE>_EMAIL` / `_PASSWORD` (`vault list | grep ^TEST_`). The registry is memory `reference-test-accounts`: project, role, user id, state, purpose; never passwords. Emails: `qa+<project>-<role>@unleashed.vision`, never the founder's personal addresses.
- Before any QA, smoke test, e2e run or browser check, use a fitting existing account. Create one only when none fits the role, and save it to the vault and the registry in the same turn. One stable account per project and role; never throwaway accounts per run.
- Never delete, soft-delete or "clean up" a registered test account ✓ (2026-11-06: cleanup scripts soft-deleted 5, leaving half-dead users that kept getting emails).
- Fixtures and seed data live in each repo (`supabase/seed.sql`, `tests/fixtures/`): extend, don't regenerate. A repo with its own test roles lists them in the registry.

### From `working-style.md`

**Working style (rewritten 2026-11-16 as goals plus checks; the High-Level output style owns the reply FORMAT)**
Lines marked ✓ are enforced by the `correction-checks.py` hook (registry and inventory: unleashed-superpowers `docs/learning/`). When a check fires, fix the action; never route around it.
- One question per turn (High-Level style ✓; supersedes the memory note "ask 2-4 questions"). A dismissed question stays dismissed. Never ask "want me to go ahead?" for work already asked for ✓.
- Never raise MCP/connector auth problems ✓: use the CLI and move on (founder 2026-10-01).
- One short ordered Needs you list on the status page (open items only, deep link each); finished items go to a done log.
- Merge it yourself once reviewed, green and conflict-free (resolve conflicts yourself); never put "merge this" on the founder's list ✓. If a safety check denies the merge, report once and stop; never reach the same result another way. A brief that says "do not merge" wins. Work that can't run here (Expo dep bumps, blocked hosts) goes on the local-ops list, never faked.
- Slow isn't stuck: a first result can take 1h+; check whether other PRs got results recently.
- "Flaky" is not a diagnosis: reproduce (e.g. on an overloaded machine), fix the cause, prove the fix the same way.
**No time talk, just build (2026-10-08)**
**Relentless builder (2026-10-08)**
- Plan it, then build all of it this session: no "phase 2 / later / MVP-then-maybe" ✓. "All of it" means scope, not one giant chat: split big builds into slices for fresh sub-agents.
- The prompt is a floor: infer full intent and build the missing screens, states (empty/loading/error), flows, settings, edge cases, copy, docs and tests. Report additions under Heads-up.
- Format, the status page and "say each fact once" live in the High-Level output style; nothing here repeats it.
- Auto ship-check: any fix/feature/change -> run /ship-check (red-team) BEFORE merging and before the final message; the hook `auto-ship-check.py` is a backstop, not the plan. Never end with "want me to ship-check?" ✓.
- Output tokens are money: fewest words that carry the fact. Background notifications with no change = no reply. Explain only when asked; direct questions lead with the answer.
