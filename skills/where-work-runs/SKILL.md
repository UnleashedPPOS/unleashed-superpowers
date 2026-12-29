---
name: where-work-runs
description: "Where each kind of work runs (cloud sandbox, Netcup server, laptop), what to do when one is at its limit, CI waiting and merge trains, routines (RemoteTrigger) and disk hygiene. Also how to split a long dictated message into jobs and make sure a cloud job really started. Use when one message holds several asks, before starting a cloud job, before heavy work (test suites, installs, builds, Docker, deno), when waiting on CI or PR checks, when scheduling or re-templating routines, when the laptop or server is slow or full, or when the words Netcup, cloud routine, RemoteTrigger, lanes-wait, merge train, load, swap or disk space come up. SKIP for a quick edit or lookup."
---

# Where work runs

**Announce at start:** "I'm using the where-work-runs skill to place this work."

## Thesis
Three places, each with hard limits measured 2026-11-12 (memory `reference-where-work-runs`). Put work where it fits, check the gauge once before heavy work, and never fix overload by deleting things that serve users.

## When this fires
- Before a test suite, install, build, Docker build or deno test.
- Waiting on CI, merging a queue, or scheduling a routine.
- A machine looks slow, full or rate-limited.
- One message asks for several things, or a job is about to start in the cloud.

## Mandatory checklist

### Pass 1: place the work
1. **Cloud sandbox** (per run: 4 vCPU, 15 GB RAM, 30 GB disk, Postgres 16, Redis, Playwright Chromium, sudo, apt). Unit tests, typecheck, lint, web builds, e2e against a local server, review. unleashedos there: install 4s, typecheck 33s, lint 15s, 5,293 unit tests 3m19s, build 22s. Cannot: Docker, deno, supabase/vercel/aws CLIs, vault secrets, ssh to Netcup, or reach Groq, OpenRouter, Expo, Apple, Google, YouTube. Start Postgres as a non-root user.
2. **Netcup** (4 vCPU, 7.8 GB RAM, swap in use, load above core count). Always-on services, Docker builds, deno tests, deploys only. CI finishes ~12 jobs an hour, one at a time; PR checks wait 2h+. Never add test load, never raise CI parallelism. Its `/tmp` is 3.9 GB of RAM: build in `/opt/ci-workdirs` or `/var/tmp`; `/usr/local/sbin/tmp-hygiene.sh` runs hourly.
3. **Laptop.** Vault secrets, deploy CLIs, the built-in browser, phone builds. No test suites or installs while more than 3 chats are open.
4. Cloud first: anything that can run in the cloud runs as a one-shot cloud routine with an explicit model (`Agent isolation:"remote"` silently runs LOCALLY).

### Pass 2: check the gauge once (never a loop)
1. Laptop: `memory_pressure | tail -1; sysctl vm.swapusage; uptime; df -h / | tail -1`.
2. Server: `ssh netcup-render 'uptime; free -m | sed -n 2p; df -h /tmp / | tail -2'`.
3. Cloud has no gauge: it is full when a run 429s, times out or the probe fails.

### Pass 3: act on limits (founder 2026-11-14)
1. **Laptop over** (free memory under 30%, swap over 4 GB, load over 8, disk under 25 GB, or more than 3 chats): no local sub-agent, install or suite; move work to the cloud; vault/deploy work runs alone. Run `/mac-tuneup`, name chats to close, never quit the founder's apps. Disk under 25 GB: stop builds and downloads.
2. **Server over** (load above 4, swap over 10 GB, `/tmp` over 80%, ENOSPC): add nothing; Docker builds and deno tests queue; PR checks go through cloud CI. `/tmp` over 80%: run the hygiene script first. Never raise parallelism, restart the runner or cancel queued jobs.
3. **Cloud over** (429, usage limit, timeout, blocked host): run 1-2 at a time. A PR check just waits for the server fallback. Ad hoc runs go to the laptop only if it is under its limits; else queue and say "waiting on cloud" once.
4. **All three full:** production fixes, then merges, then everything else waits. Report once what is parked and why.
5. Never fix overload by deleting volumes, rollback-tagged images or stopped product containers, or by touching Arena.

### Pass 4: split the message, one job per chat (founder 2026-12-29)
He dictates many asks at once. A chat that does them all re-reads everything on every step, so the chat he talks to stays small and the big jobs run elsewhere.
1. Write every ask on one list (the status page if there is one, else the task list). Merge duplicates, keep his order, drop nothing.
2. **Small** (a question, one edit, a handful of calls): do it here, now.
3. **Big** (its own branch, PR or research): start it as its own cloud job with the brief below. It gets only its own ask, not the whole message. Two asks that touch the same files are one job.
4. **Big but tied to this Mac** (vault secrets, deploys, ssh, the browser, the phone build): do it here, one at a time, or in its own chat; never more than two local jobs at once.
5. At most 3 cloud launches at a time ("Too many tasks at once" kills the start); start the next when one finishes.
6. When he adds something later, send it to the job it belongs to (a follow-up run on the same branch); don't redo that job here.
7. Each job ends with a handoff note in its PR body: what is done, what is left, what needs him. This chat checks the PR, not just the note, then updates the one list.

### Pass 5: make sure a cloud job really started
Seven runs sat frozen in December 2026 on an approval question nobody saw, and others never got a machine.
1. **Before:** give explicit `allowed_tools` with nothing that asks him, and the unattended line from the brief. `model-guard.py` refuses the launch otherwise. Pass `clear_mcp_connections: true` unless the job needs a connector.
2. **Start now:** `create` with a far-off `run_once_at`, then `run` (keep the `session_id` it returns), then at once `update` with `enabled:false`: otherwise the booking stays live and the job runs a second time. Switching it off does not stop the run. A booked time can fire 5 to 10 minutes late.
3. **Check once, a few minutes later:** `get_run_log`. Tool calls in the log mean it is working. "Allocating sandbox" and nothing else, `env[error]` or a `permission prompt` as the last line mean it is not.
4. **Not working:** "Too many tasks at once" → `run` it again once another finishes. Permission prompt → fix the brief so it isn't needed, then `run` again. Usage limit → one line in `deferred-work.md` with the reset time.
5. `cloud-launch.py` keeps the ledger from these calls and stops the wrap-up once if a job was never seen working. The progress guardian sweeps the rest (`cloud-launch.py --open`).
6. Tell him a job is running only after step 3.
7. Launch from the chat on the Mac: a job started by another cloud job is not in this ledger.

## Catalogue: CI and merging
- One blocking watcher: `~/.claude/bin/lanes-wait OWNER/REPO#N ...` in the background (exit 0 any change, 2 timeout, 1 gh failed); `--once` = one snapshot; `--comments '^R[0-9]+ (review|follow-up)'` also wakes on review verdicts. It must exit on a ~60 min stall (2026-10-01 one sat 9h on a frozen box).
- One consolidated check for all lanes at most every 30+ min.
- Cloud lanes never wait on self-hosted CI: they make PRs ready and a local merger merges (`~/.claude/bin/pr-auto-merge`). More than 10 PRs queued → one merge-train PR per repo labelled `ci:priority` (memory `merge-train-playbook`).

## Catalogue: briefs (lanes, routines, sub-agents; council audit 2026-11-16)
A brief states the outcome and the bar, not the steps. The agent picks the steps, because a step list goes stale as soon as the code turns out different from what its writer pictured. Use these parts under a four-line Heads-up (skill `heads-up-block`):
```text
Heads-up: missing <...> | could go wrong <...> | already exists <...> | newer or better <...> (`none found` where nothing real).
Goal: <the outcome, in the founder's words, and why it matters>.
Constraints: money <spend cap; OpenRouter only in the OS app>; safety <prod data, merge or not, secrets, destructive git>; model policy <model; sub-agent budget: at most N, Sonnet build, Haiku mechanical, Opus review, never Fable>.
Done when: <the check that proves it: a command and its expected result, an eval score, a PR state, a screenshot>.
Unattended: nobody can approve a prompt. If a step is refused, use a safe way round or leave it, finish the rest and list it under Needs you in the PR. Use full literal paths in rm.
Report: <where the result goes (PR body, status page link), as short as the evidence allows>. Context: <repo, files, links, what is ruled out>.
```
- Give steps only where the order is itself a constraint (migration before deploy), or for mechanical Haiku jobs, which name the exact files and change.
- If you can't write a check that proves success, you don't understand the task well enough to hand it off. Work out the check first.
- Routine prompts use the same shape, and model-guard checks their model, cap, tools and unattended line. Examples: the migration routine in `llm-provider-chain` and `docs/learning/monthly-prune.md`.

## Catalogue: routines (RemoteTrigger)
- `list` returns 300KB+, `list_runs`/`get_run_log` ~10KB each: never poll in a loop; `get` one id or save to a file and summarise.
- No per-PR "re-check CI" routines; one watcher for all.
- Explicit model per routine: Haiku watchers/status, Sonnet builds, Opus planning, review and safety-critical work; never Fable.
- Booked routines are prompt snapshots: when /red-team, /ship-check or a rule changes, re-template the pending ones in a small session.

## Catalogue: disk hygiene (228 GB laptop)
- Remove your worktree the moment its PR merges (`git worktree remove <path>`).
- No `bun install` / `uv sync` / `npm i` in a throwaway worktree unless the task runs code there.
- Don't clone a repo just to read it (`gh api`, `gh repo view`, a cloud routine). `~/bin/disk-maintenance.sh` runs daily (`restore <repo>` brings an offloaded repo back).

## Anti-pattern flags
- "I'll just run the suite locally" with 4 chats open → cloud.
- "CI looks stuck, push again" → blocked by the correction check; check other PRs' recent results first.
- "Raise the runner's parallelism" → never.

## Integration with other skills
- `mac-tuneup` when the laptop is over its limit.
- `session-handoff` when waiting more than 5 minutes, and for the note a finished job leaves.

## Red flags
| Thought | Reality |
|---|---|
| "The server can take one more job" | It is already over its core count; add nothing. |
| "I'll poll the routine list" | 300KB per call. One `get` or one watcher. |
| "Delete old images to free space" | Rollback images serve users. Run hygiene scripts instead. |

## Reference
- Memory `reference-where-work-runs`, `merge-train-playbook`.

## Full rule text (moved out of the always-loaded files)

### From `token-discipline.md`

**Token discipline (rewritten 2026-11-16)**
Why: every turn re-reads the whole chat, so cost ~ turns x context size. Levers: fewer turns, smaller context, cheaper model. Where work runs (cloud, Netcup, laptop), overload fallbacks, routines, merge trains and disk hygiene: skill `where-work-runs`, loaded before heavy work, CI waits or routines.
**Tool calls (biggest lever)**
- Batch: independent reads/greps/commands go in ONE message (parallel calls) or one script. The `serial-call-nudge.py` hook warns after 8 single calls in a row.
- Read a file region once, in a generous chunk; never many `sed -n` slices; don't re-grep what you have. Investigate with one broad gather, then act.
- Several edits to a file go in one message. Don't re-read just-edited files or re-verify what a tool already confirmed.
- Never send "still waiting" turns; nothing changed -> end the turn silently. Blocked on CI or the founder: say it ONCE, then back off to every few hours.
- Waiting > 5 min: end the turn, write state to a handoff file, resume via notification or ScheduleWakeup (1200s+). One watcher for all PRs (`~/.claude/bin/lanes-wait`), never a poll loop and never a sleep inside a big session; it must exit on a ~60 min stall.
- Token discipline is HOW work is done, never WHETHER: context size is never a reason to defer, descope or skip. Never tell the founder you're "keeping the session small" ✓.
- No new chat per small task (founder 2026-11-22: laptop freezes); group work, keep chats lean. Unattended work runs through auto-compactions; never stop or ask for a new chat because context is big (the 4-compaction hook means "fresh chat for the next job", not stop). The NEXT big job is its own cloud job (Pass 4); if it must run on this Mac, a fresh chat with a handoff and paste-in starter.
- autoCompactWindow is 300000; don't raise it, and never commit a different number in a repo's `.claude/settings.json` ✓.
**Models and delegation (the one model table)**
- **Model policy (founder HARD RULE 2026-11-16): plan in Opus -> build in Sonnet (Haiku for fully specified mechanical work) -> review + ship-check in Opus. NEVER Fable (`claude-fable-5-2`) for lanes, routines or sub-agents** ✓ (two lanes died on the weekly Fable limit). Every build routine gets a matching Opus review routine booked at the same time. Enforced by `hooks/model-guard.py`: denies Fable, unset models, non-Opus reviews and uncapped routine prompts.
- **Sub-agent budget ("you be the CFO"):** each sub-agent is a fresh context start (~40k). A lane or chat does its own build; at most 3 sub-agents per lane/chat unless the work truly splits into independent slices; reuse one via SendMessage for follow-up rounds. Every lane prompt states its cap.
| `sonnet-builder` | sonnet | **Default build**: features, known-cause fixes, refactors, routine reviews, research, write-ups |
| `haiku-worker` | haiku | Fully specified work: sweeps, CI/PR watching, merging, plumbing, renames, tests to spec, doc fixes, summaries |
| `opus-thinker` | opus | Planning, review + ship-check, and genuinely hard calls: design, non-obvious root causes, audits/red-team, risky decisions. Never routine review fan-out |
- Main chat defaults to Sonnet; Opus only for planning, review or a hard stretch, then back. A main chat not on Opus orchestrates and sends hard thinking to `opus-thinker`.
- Unsure which tier: pick the cheaper one and escalate one tier only when the result is weak or the agent says it's unsure. Briefs give goal, constraints (money, safety, model policy) and the success check, not steps (skill `where-work-runs`).
- Effort medium by default; `high` only when hard (unclear root cause, security/money/prod data); `xhigh` for the hardest only. Never raise by habit.
- Sub-agents work silently and return ONE result, as short as the evidence allows; not for a 1-3 call lookup. Ad-hoc agents must pass `model:`. Fork only when the task needs this chat's context and context < ~60k.
- Cloud first: work that can run in the cloud runs as a one-shot cloud routine; stay local only for vault secrets, DB/deploy CLIs, ssh and the built-in browser; at most ONE local sub-agent at a time (8GB laptop).
- No whole-file Reads of large files; filter big output and print only the answer. Don't load connectors you don't need; use CLIs (vercel/gh/supabase/apify/playwright-cli/ctx7).
- Always-loaded rules have a word budget (`tests/learning/test_word_budget.py`); detail goes in skills or memory loaded on demand.
