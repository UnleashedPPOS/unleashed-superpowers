# Token discipline

Cost ~ turns x context size: fewer turns, smaller context, cheaper model. Before heavy work, CI waits or routines load skill `where-work-runs`.

## Tool calls
- Batch independent reads/greps/commands into ONE message or script. The `serial-call-nudge.py` hook warns after 8 single calls.
- Read a file region once, in one generous chunk; never many `sed -n` slices; don't re-grep. One broad gather, then act.
- Several edits to a file go in one message; don't re-read just-edited files or re-verify what a tool confirmed.

## Waiting
- Never send "still waiting" turns; nothing changed -> end the turn silently. Blocked on CI or the founder: say it ONCE, then back off to hours.
- Waiting > 5 min: end the turn, write a handoff file, resume by notification or ScheduleWakeup (1200s+). One watcher for all PRs (`~/.claude/bin/lanes-wait`), never a poll loop, never a sleep inside a big session; it must exit on a ~60 min stall.

## Session size
- Context size is never a reason to defer, descope or skip. Never tell the founder you're "keeping the session small" ✓.
- **One job per chat.** Several asks in one message: make one list, do the small ones here (no new chat per small task), start each big one as its own cloud job, pass on later additions, keep the list. Steps: `where-work-runs`, Pass 4.
- Never stop or ask for a new chat over big context; unattended work runs through auto-compactions.
- autoCompactWindow is 300000; don't raise it or commit another number in a repo ✓.

## Models and delegation
- **Model policy (HARD RULE): plan in Opus -> build in Sonnet (Haiku for fully specified mechanical work) -> review + ship-check in Opus. NEVER Fable (`claude-fable-5-2`) for lanes, routines or sub-agents** ✓. Every build routine gets a matching Opus review routine booked at the same time (`hooks/model-guard.py` enforces).
- **Sub-agent budget:** a lane or chat does its own build; at most 3 sub-agents per lane/chat unless the work splits into independent slices; reuse via SendMessage. Every lane prompt states its cap.

| Agent | Model | Use for |
|---|---|---|
| `sonnet-builder` | sonnet | **Default build**: features, known-cause fixes, refactors, routine reviews, research |
| `haiku-worker` | haiku | Fully specified: sweeps, CI/PR watching, merging, plumbing, renames, tests to spec, docs |
| `opus-thinker` | opus | Planning, review + ship-check, hard calls (design, root cause, audits, risk). No routine review fan-out |

- Main chat defaults to Sonnet; Opus only for planning, review or a hard stretch. Not on Opus: send hard thinking to `opus-thinker`.
- Unsure which tier: pick the cheaper one and escalate one tier only if the result is weak or the agent says it's unsure. Briefs give goal, constraints and success check, not steps.
- Effort medium by default; `high` only when hard (unclear cause, security/money/prod data); `xhigh` hardest only. Never raise by habit.
- Sub-agents work silently, return ONE result, as short as the evidence allows; not for a 1-3 call lookup. Ad-hoc agents must pass `model:`. Fork only if this chat's context is needed and < ~60k.
- Cloud first: work that can run in the cloud runs as a one-shot cloud routine, and you check each really started; local only for vault secrets, DB/deploy CLIs, ssh, built-in browser; at most ONE local sub-agent at a time.

## Keep context lean
- No whole-file Reads of large files; filter big output. Don't load unneeded connectors; use CLIs.
- Always-loaded rules have a word budget (`tests/learning/test_word_budget.py`); detail goes in skills or memory.
