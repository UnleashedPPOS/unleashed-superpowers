# Always-loaded trim, 2026-12: where every replaced or removed line now lives

Each line below is copied word for word into the skill named. A short form of the rule stays always loaded unless the last column says otherwise.

| File:line | Line (start) | Full text now in | Short form still always loaded |
|---|---|---|---|
| `cloud-kit/rules/git-workflow.md:3` | Auto-commit without asking when the founder's intent is clea | skill `rule-details` | same line |
| `cloud-kit/rules/git-workflow.md:6` | PRs: read the full commit history and git diff <base>...HEAD | skill `rule-details` | same line |
| `cloud-kit/rules/llm-provider-chain.md:1` | LLM providers (HARD RULE, 2026-11-11; the one home for OpenR | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/llm-provider-chain.md:3` | Founder 2026-11-11: Apple can use the app at any point durin | skill `llm-provider-chain` | no (reason/date only) |
| `cloud-kit/rules/llm-provider-chain.md:5` | OpenRouter is reserved for the live Unleashed OS mobile app  | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/llm-provider-chain.md:6` | Inside the OS app OpenRouter may stay the first hop only whi | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/llm-provider-chain.md:7` | Everything else uses the chain AWS Bedrock (OpenAI-compatibl | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/llm-provider-chain.md:8` | Never Cerebras, Fireworks, DeepSeek direct or Gemini ✓. Neve | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/llm-provider-chain.md:10` | Before adding or changing any LLM call, check which provider | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/llm-provider-chain.md:11` | Endpoints, model ids, request quirks, eval-to-switch rules,  | skill `llm-provider-chain` | same line |
| `cloud-kit/rules/research-memory.md:1` | Research is saved once, then updated, never redone (2026-10- | skill `research-memory` | same line |
| `cloud-kit/rules/research-memory.md:3` | Founder: "get it saved in the Unleashed memory so you don't  | skill `research-memory` | no (reason/date only) |
| `cloud-kit/rules/research-memory.md:6` | After researching, every time: raw sources and a self-contai | skill `research-memory` | same line |
| `cloud-kit/rules/research-memory.md:7` | Cloud session: clone unleashed-memory and push there; if tha | skill `research-memory` | same line |
| `cloud-kit/rules/research-memory.md:8` | Steps, tools (last30days, local yt-dlp) and memory-file form | skill `research-memory` | same line |
| `cloud-kit/rules/share-setup.md:1` | Share every setup change through unleashed-superpowers (2026 | skill `rule-details` | same line |
| `cloud-kit/rules/share-setup.md:3` | Founder: other people should be able to have the same setup, | skill `rule-details` | no (reason/date only) |
| `cloud-kit/rules/share-setup.md:5` | A session that changes how Claude works (rule, hook, skill,  | skill `rule-details` | same line |
| `cloud-kit/rules/share-setup.md:6` | Then bash scripts/build-cloud-manifest.sh, bump .claude-plug | skill `rule-details` | same line |
| `cloud-kit/rules/share-setup.md:7` | Strip anything personal first: secrets, phone numbers, custo | skill `rule-details` | same line |
| `cloud-kit/rules/test-accounts.md:1` | Test accounts and fixtures: reuse, never recreate (HARD RULE | skill `rule-details` | same line |
| `cloud-kit/rules/test-accounts.md:3` | Founder: "they should just be stored somewhere so that we ca | skill `rule-details` | no (reason/date only) |
| `cloud-kit/rules/test-accounts.md:5` | Credentials live in the vault as TEST_<PROJECT>_<ROLE>_EMAIL | skill `rule-details` | same line |
| `cloud-kit/rules/test-accounts.md:6` | Before any QA, smoke test, e2e run or browser check, use a f | skill `rule-details` | same line |
| `cloud-kit/rules/test-accounts.md:8` | Never delete, soft-delete or "clean up" a registered test ac | skill `rule-details` | same line |
| `cloud-kit/rules/test-accounts.md:10` | Fixtures and seed data live in each repo (supabase/seed.sql, | skill `rule-details` | same line |
| `cloud-kit/rules/token-discipline.md:1` | Token discipline (rewritten 2026-11-16) | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:3` | Why: every turn re-reads the whole chat, so cost ~ turns x c | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:5` | Tool calls (biggest lever) | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:6` | Batch: independent reads/greps/commands go in ONE message (p | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:7` | Read a file region once, in a generous chunk; never many sed | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:8` | Several edits to a file go in one message. Don't re-read jus | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:11` | Never send "still waiting" turns; nothing changed -> end the | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:12` | Waiting > 5 min: end the turn, write state to a handoff file | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:15` | Token discipline is HOW work is done, never WHETHER: context | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:16` | No new chat per small task (founder 2026-11-22: laptop freez | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:17` | autoCompactWindow is 300000; don't raise it, and never commi | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:19` | Models and delegation (the one model table) | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:20` | Model policy (founder HARD RULE 2026-11-16): plan in Opus -> | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:21` | Sub-agent budget ("you be the CFO"): each sub-agent is a fre | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:25` | / sonnet-builder / sonnet / Default build: features, known-c | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:26` | / haiku-worker / haiku / Fully specified work: sweeps, CI/PR | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:27` | / opus-thinker / opus / Planning, review + ship-check, and g | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:29` | Main chat defaults to Sonnet; Opus only for planning, review | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:30` | Unsure which tier: pick the cheaper one and escalate one tie | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:31` | Effort medium by default; high only when hard (unclear root  | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:32` | Sub-agents work silently and return ONE result, as short as  | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:33` | Cloud first: work that can run in the cloud runs as a one-sh | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:36` | No whole-file Reads of large files; filter big output and pr | skill `where-work-runs` | same line |
| `cloud-kit/rules/token-discipline.md:37` | Always-loaded rules have a word budget (tests/learning/test_ | skill `where-work-runs` | same line |
| `cloud-kit/rules/user-handoffs.md:1` | Founder hand-offs and credentials (HARD RULE, 2026-06-04) | skill `founder-handoffs` | same line |
| `cloud-kit/rules/user-handoffs.md:3` | Credentials, accounts, logins, 2FA, billing, API keys, OAuth | skill `founder-handoffs` | same line |
| `cloud-kit/rules/user-handoffs.md:5` | Each hand-off step: what it unlocks and what happens if skip | skill `founder-handoffs` | same line |
| `cloud-kit/rules/user-handoffs.md:6` | Verify every URL before giving it (fetch the docs, read proj | skill `founder-handoffs` | same line |
| `cloud-kit/rules/user-handoffs.md:10` | Deep-link patterns (Slack webhook, Supabase, Vercel, GitHub  | skill `founder-handoffs` | same line |
| `cloud-kit/rules/working-style.md:1` | Working style (rewritten 2026-11-16 as goals plus checks; th | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:3` | Lines marked ✓ are enforced by the correction-checks.py hook | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:7` | One question per turn (High-Level style ✓; supersedes the me | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:8` | Never raise MCP/connector auth problems ✓: use the CLI and m | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:9` | One short ordered Needs you list on the status page (open it | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:10` | Merge it yourself once reviewed, green and conflict-free (re | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:15` | Slow isn't stuck: a first result can take 1h+; check whether | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:17` | "Flaky" is not a diagnosis: reproduce (e.g. on an overloaded | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:24` | No time talk, just build (2026-10-08) | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:27` | Relentless builder (2026-10-08) | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:28` | Plan it, then build all of it this session: no "phase 2 / la | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:29` | The prompt is a floor: infer full intent and build the missi | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:33` | Format, the status page and "say each fact once" live in the | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:34` | Auto ship-check: any fix/feature/change -> run /ship-check ( | skill `rule-details` | same line |
| `cloud-kit/rules/working-style.md:35` | Output tokens are money: fewest words that carry the fact. B | skill `rule-details` | same line |
| `output-styles/high-level.md:9` | The user reads only the ending of each reply. Do the work ju | skill `high-level` | same line |
| `output-styles/high-level.md:14` | No mid-task messages: ZERO text in chat while working (found | skill `high-level` | same line |
| `output-styles/high-level.md:19` | Three short lines at most, about 50 words (founder 2026-12-2 | skill `high-level` | same line |
| `output-styles/high-level.md:21` | The sections below are for a STOP / NOT SHIPPABLE state in c | skill `high-level` | same line |
| `output-styles/high-level.md:23` | Needs you: every step only the user can do, each with a deep | skill `high-level` | same line |
| `output-styles/high-level.md:24` | Done: what shipped. For each item give the PR link and say w | skill `high-level` | same line |
| `output-styles/high-level.md:25` | Remaining: write "No known bugs, nothing left" ONLY if the w | skill `high-level` | same line |
| `output-styles/high-level.md:26` | Heads-up: anything else the user should know. That covers ri | skill `high-level` | same line |
| `output-styles/high-level.md:27` | Proof: concrete evidence such as a merged PR link, "N passed | skill `high-level` | same line |
| `output-styles/high-level.md:28` | Continue in a new chat: if the session keeps a handoff or pr | skill `high-level` | same line |
| `output-styles/high-level.md:34` | Every message after the first (a wake-up, an agent notificat | skill `high-level` | same line |
| `output-styles/high-level.md:36` | Open items already reported are not re-listed unless their s | skill `high-level` | same line |
| `output-styles/high-level.md:37` | Don't re-send Needs you steps, Proof or the paste-in starter | skill `high-level` | same line |
| `output-styles/high-level.md:42` | A fact goes in exactly one section. Don't restate a Done ite | skill `high-level` | same line |
| `output-styles/high-level.md:43` | Each new message reports only what CHANGED since the last on | skill `high-level` | same line |
| `output-styles/high-level.md:44` | Never report bugs that were found and fixed, review rounds,  | skill `high-level` | same line |
| `output-styles/high-level.md:46` | Status page, not chat (2026-10-10) | skill `high-level` | same line |
| `output-styles/high-level.md:48` | Each piece of work gets ONE HTML status page, published with | skill `high-level` | same line |
| `output-styles/high-level.md:49` | No Done section. When an item finishes, delete it from the p | skill `high-level` | same line |
| `output-styles/high-level.md:50` | Everything the founder asks in chat, every council verdict a | skill `high-level` | same line |
| `output-styles/high-level.md:51` | Republish only when something the founder would notice chang | skill `high-level` | same line |
| `output-styles/high-level.md:52` | When something changes, edit that page and republish to the  | skill `high-level` | same line |
| `output-styles/high-level.md:53` | The chat reply is at most one line plus the page link (plus  | skill `high-level` | same line |
| `output-styles/high-level.md:54` | Record the page's link in the handoff file. | skill `high-level` | same line |
| `output-styles/high-level.md:55` | Never write the same status in both places. Once a page exis | skill `high-level` | same line |
| `output-styles/high-level.md:56` | Update the page with small Edit calls, not a full rewrite: t | skill `high-level` | same line |
| `output-styles/high-level.md:57` | Still said in chat, in full: STOP / NOT SHIPPABLE states and | skill `high-level` | same line |
| `output-styles/high-level.md:58` | Long work keeps the page live. Republish the page about ever | skill `high-level` | same line |
| `output-styles/high-level.md:59` | Sub-agents never publish a page, even when they have the Art | skill `high-level` | same line |
| `output-styles/high-level.md:60` | No Artifact tool in the session: the founder can't open a fi | skill `high-level` | same line |
| `output-styles/high-level.md:61` | The paste-in starter ("Continue in a new chat") is still all | skill `high-level` | same line |
| `output-styles/high-level.md:65` | A question gets the answer first, in one to three sentences. | skill `high-level` | same line |
| `output-styles/high-level.md:66` | Ask at most one question per turn. Otherwise take the sensib | skill `high-level` | same line |
| `output-styles/high-level.md:67` | Give no background or reasoning unless asked. If detail will | skill `high-level` | same line |
