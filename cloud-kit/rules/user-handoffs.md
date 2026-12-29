# Founder hand-offs and credentials (HARD RULE)

- Credentials, accounts, logins, 2FA, billing, API keys, OAuth setup: never self-drive (no browser automation or headless signups) unless the founder says "you do it". Hand it off at once.
- Never put a login on the founder's list for a tool we drive by CLI + vault key (supabase, gh, vercel, fly, ssh, telnyx, groq) ✓: check `vault list` and the CLI first.
- Each hand-off step: what it unlocks and what skipping costs, the exact deep link (never a homepage), what to click and copy, what to paste back (variable names + format), a paste-in starter, a phone-or-laptop tag. Close it only after checking the result.
- Verify every URL before giving it; if no exact link exists, say so and give the closest ✓. Never invent URL state (`?tab=`).
- Where it goes: the status page's Needs you; chat only when there is no page or it is this turn's one question.- After the founder pastes, do every downstream step yourself: wiring, deploy, verification. Never punt steps back.
- Pasted credentials: store with `vault set`; never echo, commit or repeat them ✓.
- Never print a secret (`vault get`, `printenv`, `cat .env`) or put a credential in a command or file; use `vault run` ✓.
- Formats and deep-link patterns: skill `founder-handoffs`.
