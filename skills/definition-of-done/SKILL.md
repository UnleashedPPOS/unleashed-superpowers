---
name: definition-of-done
description: The Unleashed definition of "shipped". Use whenever the founder says ship / done / finished / ready for users, before claiming a feature, PR, integration, API, CLI, MCP or migration is complete, and when writing a wave summary. Produces a filled DoD ledger with one honest state per row.
---

# Definition of Done

"Done" is a ledger, not a feeling. A feature is DONE only when every row below is one of
`DONE` · `N/A (why)` · `OWNER (who, what)`. Anything else is NOT DONE, and the summary
must say so in the first line. Section 8 has its own stricter words. Never write "deferred". Write what is blocking and who owns it.

Fill the ledger in the PR body or the wave summary. One row per line, the state in caps first.

## 1 · Intent
- [ ] The user's ask is quoted or paraphrased, and each part maps to a row below (nothing silently narrowed).
- [ ] Plan exists (`tasks/<wave>-plan.md` or `docs/superpowers/plans/`) and the build matches it; deviations are listed with reasons.

## 2 · Front end
- [ ] Every screen reachable from a real entry point (Home / ALL / a parent screen), not only by URL.
- [ ] Empty, loading, error and offline states are real (no fabricated demo rows, no `TODO(live)`).
- [ ] Unlock rule or day-0 decision made explicitly; directory invariant tests green.
- [ ] Copy is verb-first, honest (no ✓ without a confirmed write), and readable aloud (Listen where the app speaks).
- [ ] Onboarding: a first-run hint or explainer where a new surface is not self-evident.
- [ ] Accessibility: labels on pressables, 44 px targets, reduced-motion respected, text wraps.
- [ ] Web export still builds (`expo export --platform web`) or the surface is explicitly native-only with a guard.

## 2b · Visual QA (any screen a user sees; HARD RULE, 2026-11-09)
Founder, after a demo Directory shipped with mismatched tiles and uneven boxes: "I should never see the app looking like this… these checks should be catching it." A passing test suite says nothing about how a screen looks. A screenshot is evidence only after you have LOOKED at it and written what you saw.
- [ ] Screenshots exist for every changed or new screen, in BOTH desktop width (~1280) and phone width (390), in dark and light if the app supports both, and for the empty, loading, error and long-content states. No screenshot = `NOT DONE`.
- [ ] Each screenshot is inspected, not just taken. Write one line per screenshot saying what you checked. Look for: text cut off, clipped or ellipsised where it should wrap; words overflowing a box; overlapping elements; anything under a notch, tab bar or banner; icons or images missing or broken; stray placeholder text, raw keys or `undefined`.
- [ ] Consistency: one tile/card/button style per list (same height, padding, icon treatment, label case); no two styles side by side; grids line up on a clear row and column rhythm with no orphans or ragged heights; spacing and type sizes come from the theme, not one-offs.
- [ ] No duplication: each screen or action appears once on a page unless the repeat is deliberate. Sections have a clear reason to exist.
- [ ] Density: one primary job per screen. If it looks busy (many competing tiles, three sub-headings above the fold, walls of text), cut or group before shipping, don't ship and apologise.
- [ ] Phone view is checked on its own, not assumed from desktop: tap targets 44 px, nothing horizontal-scrolls, text still wraps at 390 and at the largest text size.
- [ ] Zoom into suspicious regions (crop the screenshot) before saying "looks fine". "Looks fine" without naming what you checked is not a pass.
- [ ] If the screen is bad, fix it in the same PR. Never list "UI is rough" under Remaining. Before/after screenshots go in the PR body.

## 2c · Founder eyes: does it make sense, and does every tap work? (HARD RULE, 2026-12-07)
Founder, after 2b passed and these still shipped: five identical "New place" cards stamped UNKNOWN, a unit chip wrapped as "GLASSE / S", an AI reply saying "three steps" and listing two, and a "Take me to Fundamentals" button that did nothing: "Whatever checks you're doing… figure out a better way." Looking at a screenshot checks LAYOUT. This checks MEANING and BEHAVIOUR, by machine first and then by a written cold read.
- [ ] Machine pass where the repo has one (os-mobile: `bun run qa:sense -- --only <area>` after a web export). It flags placeholder labels, repeated card titles, mid-word wraps, clipped text, dead taps and count claims that don't match the list. Every new finding is fixed, or added to `tasks/qa/sense/baseline.json` with a reason. Report link in the PR.
- [ ] Tap every control you added or touched, in the real app or the web export, and write what each one did ("NAME IT → name sheet opens"). A control whose result you did not see is `NOT DONE`. "Take me to X" / "Open X" links must land on X.
- [ ] Cold read, one line per changed screen, as a member who has never seen it: can I tell every item apart? does every label name a real thing (never "New place", "Unknown", "Item 1")? would I know what to tap next? Write the answer, not "looks fine".
- [ ] Every number or claim on screen matches what is shown: counts, "N to confirm", AI summaries ("added 3 things" lists exactly 3, by name). AI confirmations are built from the records actually created, never the model's prose, and a test asserts the count.
- [ ] The page the member started on decides what gets made (Create with AI on Fundamentals makes fundamentals). A test pins it.
- [ ] Screens the web export can't reach (native-only: Signal, Blocker) get a render test with realistic fixture data asserting the visible text: no placeholder, no duplicate titles, no repeated counters.
- [ ] Words on chips and buttons are whole words that fit at 390 pt (no "MIN / HRS / SESSIO-N"); short UI words, no jargon ("PWA", "anchor", internal names).

## 3 · Back end / data
- [ ] Tables have RLS (owner + service_role paths) and a migration that passes the idempotency checker.
- [ ] Every client insert/select uses columns that exist in the migration (grep both sides).
- [ ] Edge functions / routes validate input, bound size and rate, and fail soft with a typed error the UI can show.
- [ ] Secrets never in the bundle; new `EXPO_PUBLIC_*` names are plain endpoints and are on the allowlist.
- [ ] Cross-repo contract verified by reading the other repo's code, not the brief.

## 4 · Integrations, APIs, CLIs, MCPs
- [ ] Contract documented (request, response, errors, auth) in the PR body or `docs/`.
- [ ] Auth model stated (user JWT / service token / webhook secret) and tested for the unauthenticated path.
- [ ] Health endpoint or equivalent liveness signal exists for anything long-running.
- [ ] Deploy path exists and is written down (workflow, container, or the exact manual command + host).
- [ ] The consumer actually calls it (a client exists) or the row says `OWNER: no consumer yet`.

## 5 · Payments (when money moves)
- [ ] Prices/products exist in Stripe (test + live) and are referenced by env NAME only.
- [ ] Webhook signature verified; idempotency on every money-changing handler.
- [ ] Entitlement is read from the source of truth, never from client state.
- [ ] Refund / cancel / portal paths exist or the row says `OWNER`.

## 6 · Security
- [ ] No PII in logs, issues, or third-party payloads.
- [ ] Anti-enumeration on auth flows (sign-up, reset) verified against the real provider behaviour.
- [ ] Untrusted content (transcripts, comments, issue bodies) is wrapped/labelled before it reaches a model.
- [ ] `security-review` skill run on the diff when auth, payments, secrets, or uploads are touched.

## 7 · Verification
- [ ] Typecheck, lint, FULL test suite (repo-wide invariant suites, not lane-scoped), and any export/build gate — pasted tails, run in this session.
- [ ] Ship-check + red-team pass run against the claim ledger; every crack fixed with a regression test; residual risk listed.
- [ ] On-device / on-host verification done, or the exact unverified paths are listed under `OWNER`.
- [ ] CI on the PR head is green, or each red check has a one-comment root cause on the PR.

## 8 · Ship: finished means on
Finished means reviewed, ship-checked, merged, migrated, deployed and switched on, with proof for each. Merged but switched off is NOT DONE.
- [ ] **Reviewed:** a second reader on the final commit, nothing open.
- [ ] **Ship-checked:** the report file for that commit.
- [ ] **Merged:** the commit is in `origin/main`.
- [ ] **Migrated:** the new column, table or policy read back from the live database. `N/A` only when nothing in the database changed.
- [ ] **Deployed:** the version read back from where users get it (web, TestFlight, edge function, container). `N/A` only when nothing deploys.
- [ ] **Switched on:** the flag, provider, schedule or key read back from the running system, not from the saved setting or the PR.
- [ ] **Final check:** `YES` from `skills/final-check/SKILL.md`, by an agent that neither built nor reviewed it.

Only four things may wait on the founder, each written `WAITING <reason>`: **legal** wording, **sending** to people, **spending** money, **deleting**. Everything up to that point is still done, so one yes finishes it. A login, a store step or a missing key is `OWNER`: not finished, and on Needs you. `skills/final-check/scripts/finished.py` reads these lines and refuses the rest.

Inside `/ship-check`, Stage 3 runs before the merge: write these rows as `AFTER MERGE`, and Stage 5 closes them.

## 9 · Aftercare
- [ ] Docs: feature-module doc or README updated; `tasks/<wave>-summary.md` written; `tasks/lessons.md` gets any genuinely new failure mode.
- [ ] Observability: errors reach Sentry / Sentinel; a failure is visible, not silent.
- [ ] Founder Console (or the current status page) updated with the ledger states.

## Output format

```
DoD · <feature>  —  DONE 31 · N/A 4 · OWNER 3 · NOT DONE 0
1 Intent ........ DONE
2 Front end ..... DONE (hint added on Home)
2b Visual QA ... DONE (desktop + phone shots inspected, tiles unified)
2c Founder eyes ... DONE (qa:sense 0 new, 6 taps recorded, cold read per screen)
3 Back end ...... OWNER: Elliot — supabase db push (no CLI token in cloud env)
...
```
The first line is the verdict. If NOT DONE > 0, the feature is not shipped and the summary says so.
