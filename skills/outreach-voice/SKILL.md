---
name: outreach-voice
description: How to write any outreach message as Elliot (cold email, DM, follow-up, reply, Facebook or social post, friends-and-family message) and the mandatory check before he sees it. Use whenever a chat drafts, rewrites, judges, queues or sends outreach or Lead Gen Draft Room copy, or when the founder says "send N". SKIP for internal docs and code comments.
---

# Outreach voice

Elliot reads none of the drafts when they are uneven. The bar: a message he would send without touching it. The full rule list with dates is memory `feedback-outreach-voice-ledger.md`; the checker enforces it. You do not need to ask him for rules again ("you should really have more than enough data", 12-10).

## The shape of a first message

1. Greeting with their name, then ease in with a normal human line. Never jump from "Hey Sam" to the pitch.
2. One true, specific thing about them, taken from the lead data. If you can't point to where it came from, don't write it.
3. Who Elliot is in one line, in plain words. No bio paragraph, no feature list, one offer only.
4. Why they would care: what changes for them or their people. Don't assume pain they never mentioned.
5. One easy question. Only one `?`.
6. The call link as a quiet last line (https://cal.com/unleashed-os/discovery-call), then sign-off.

Length: DM 15-40 words (hard stop 60). Cold email under 120 (hard stop 160). Follow-up under 70. Instagram: really short.
Sign-off: business email "Kindest regards,\nElliot" (transport adds the one signature). Personal DM or email (coaches, influencers, team-finder, friends) "Cheers,\nElliot" or just "Elliot".

## Voice

Casual British, a bit cheeky, open. "to be honest", "haha", "cheers", "a proper look", "I'd always rather talk than type". Short sentences. Hardly any dashes (one at most). Plain words: "friends and family", "non-negotiables", "your people". The app "helps run your day" and "the people you choose help keep you on track".

## Never

- The App Store, TestFlight, "submitted", Google Play, download. Not even to deny it.
- "no users" / "nobody's using it" in a cold message (fine in a friends-and-family message, where he wants to be open).
- Prices, "free", discounts. The call covers it.
- "reply yes", crews, squads, pacts, "an ADHD app", "simple", "built it with AI", "ex-electrician who left site work", qualifications, "since my ADHD diagnosis", "Some context on who's asking", "every single person with ADHD", "the session is the easy part", "look-around", Strava, Duolingo or any "X for Y".
- Receptionist or websites unless this reader runs that kind of business or asked.
- Facts about them you can't back up ("your 309 Google reviews").
- Instructions inside the body (WHERE:, HOW:, Rule:, VERIFY), placeholders ({owners}, [First name]).
- Anything Courtwise (Akisia's) in Elliot's batch.
- Results of any kind (none are on record), offers that don't exist (challenges, handfuls of testers, discounts, "free"), scarcity.
- Guesses about their life ("I know you never get a minute", "if you're tired of..."), ADHD as a backstory or opener.
- Consultancy or AI-sounding words ("elevate", "tailored strategy", "unlock"), both businesses in one message.
- Saying the app books, answers enquiries or chases anyone (it runs a person's own day), or saying what it is not.

## Examples

Good (his approved email, 12-10, names and link stripped, so the checker warns on those but does not block):
> Hey Sam, hope you're well.
> I came across your agency while looking for people who work with mental health and men's health creators, and had a proper look through your roster. It's honestly the closest match to who I'm building for that I've found.
> I'm Elliot. I've always been someone who starts loads and finishes little, so I've been building an app where you can see the evidence of who you're becoming, with your people keeping you on track in a way that isn't annoying.
> I'd always rather talk than type, so if you're the same, it'd be good to grab a quick chat. A few minutes and we'll both know if there's something here.
> Cheers, Elliot

Bad (rejected 12-10: dashes, canned bio, App Store claim that was untrue, "no users", "built with AI"):
> MCP servers, voice agents, LLM evals — you're building at the layer most people don't even know exists yet. I'm Elliot — ex-electrician who left site work, taught myself to build with AI. ...just submitted to the App Store — No users yet, early days, honest.

Good (his business line, 10-30):
> We've built systems and automations for businesses to help them use AI without needing to be technical, and we build websites and custom software to fit what they need.

Bad (abrupt, feature list, hedging, 12-10):
> Hey Sam, Your roster is the people I'm building for. Unleashed is an app (daily check-ins, missions, a journal, voice updates)... It genuinely hit close to home.

Good DM (his gym example, 12-10):
> Hey, loved your reel on turning up when you don't feel like it. The most consistent I've ever been at the gym was when I went with a mate. Is that the same for your clients? Elliot

Bad (11-08, brand comparison): "Think of it as Strava for the days between sessions."

Good friends message (12-10 framing):
> I've been building this for a while and so far I haven't actually sent it to anyone. Nobody's using it yet, not even my friends or family... I want to change how group chats work so they actually help. Would you give it a go with me for a couple of weeks?

Bad (11-26, 11-08): "Reply "yes" and I'll send your claim link." / "Can I send you a look-around? No sign-up, example clients only."

Good (12-07, he liked it): "Word of mouth got them here. Online takes them further. AI set up and run for you."

Bad (11-25, invented fact): "Here's what I found in your 309 Google reviews..."

## Learn from every correction

On 27 December Elliot said the same mistakes kept coming back because each chat's corrections died with it. They now live in one store that every chat, the Draft Room and the server drafters read.

1. Before you write any message for him, personal ones included, run `~/.claude/bin/draft-lessons show --kind <kind>` (the prompt hook usually puts the list in front of you already). Don't repeat one.
2. When he changes, rejects or complains about a draft, save the lesson that same turn, before you redraft: `~/.claude/bin/draft-lessons add --rule "..." --kind <kind> [--before-file old.txt --after-file new.txt] [--never "exact words"] --said "his words"`.
3. Write the rule so a stranger could follow it: one plain sentence that would have prevented the mistake, no names or private details. Use `--never` only for wording that is always wrong in that kind, because the checker blocks it.
4. A one-off fact or a new request is not a lesson. A wrong lesson: `draft-lessons show --ids`, then `draft-lessons delete <id>`.
5. The checker reads the same lessons, so a draft that repeats one fails.

## Mandatory check

Every draft goes through the checker before it is saved, shown, queued or sent. Never hand him a draft that has not passed. Rule history: memory `feedback-outreach-voice-ledger.md`.

`~/.claude/bin/draft-lessons check --kind email_cold --file /absolute/path/draft.txt [--meta '{"who": "...", "why_fit": "..."}']`

It runs from a clean copy of `origin/main`, never the shared checkout. For stored drafts run the module in that copy:

```
W=~/Developer/.worktrees/leadgen-main
git -C ~/Developer/unleashed-leadgen fetch -q origin main
[ -d "$W" ] || git -C ~/Developer/unleashed-leadgen worktree add -q --detach "$W" origin/main
git -C "$W" checkout -q --detach origin/main && cd "$W"
vault run --keys BEDROCK_API_KEY,GROQ_API_KEY,ANTHROPIC_API_KEY,SUPABASE_DB_URL -- uv run --env-file ~/Developer/unleashed-leadgen/.env python -m unleashed_leadgen.outreach_check --asset <id>   # or --status draft --all
```

- Kinds: dm_cold, dm_reply, email_cold, email_followup, friends, fb_post, social_post, comment_reply, personal (any other message for him).
- Exit 0 = pass. Exit 1 = fail (each BLOCK and judge issue is printed with a fix). Exit 2 = unchecked (no LLM provider answered): treat as not passed.
- Fix and re-check until it passes. Never call a draft "checked" from your own reading.
- If you think a rule is wrong, say so in the report; don't route around it.

## Sending

- Run the commands below in the same `$W` copy, with SUPABASE_DB_URL in `--keys`.
- `send N` is the only send path the checker guards. `mix-*` templates (mix_worker) and campaign releases send without it, so check those texts by hand first.
- Nothing is sent unless Elliot types "send N" in the chat doing the sending. A question is never a send instruction. A relayed OK from another chat does not count.
- "send N" runs `uv run python -m unleashed_leadgen.outreach_check.queue send N --confirm "send N"` (preview with `queue list`). It sends the first N rows of the approved queue (Draft Room approve = status live, checker pass on the current body hash), in queue order, and nothing else.
- Before each send the checker runs again on the exact body; a body that changed since approval goes back to him.
- Report what went: count, channel, and any that were held and why.

## Before you say who replied

On 25 November Elliot asked whether anyone had replied and was told no. Four leads were waiting on WhatsApp, in a table the chat never read, and he found out 18 days on.

1. Whenever he asks about replies, or you report on a send, run `~/.claude/bin/replies` before you answer. It reads the unified inbox: every channel, names, what each person wants.
2. Never say "no replies" from one table or one channel. If the command fails or isn't there (cloud), say you could not check.
3. Name the channels it lists as not confirmed next to any "no replies", because a reply there may not show. The check keeps firing until you do.
4. After any batch, check the same evening and the next morning, and give him names and numbers to ring, never just a count.
