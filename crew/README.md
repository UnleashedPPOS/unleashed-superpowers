# The crew

Every skill, command, helper, hook, tool and AI: what it does, who made it, its licence, exact version and what it can touch.
The Crew screen in Unleashed OS shows it.

| Job | Command |
|---|---|
| Rebuild the register | `python3 scripts/crew/register.py [--pack name=folder]` |
| The four tests on one skill | `python3 scripts/crew/prove.py unleashed-superpowers:<name>` |
| Look for newer outside versions | `python3 scripts/crew/daily.py` |
| Pin a candidate version / go back one | `daily.py use <pack>` / `daily.py back <pack>` |
| Carry out the screen's buttons and send it the facts | `vault run -- python3 scripts/crew/sync.py --transcripts ~/.claude/projects` |

**States.** Works, Not tested yet, Broken (being fixed), Paused. A proof counts only for the exact version and the exact AI
it was made on, and runs out after 30 days. A run that errors records nothing. Installed is never shown as working.

**Test cases** live in `tests/<pack>--<name>.json`: five `turns_up` requests, five `stays_out` near misses and three `jobs`
graded by code (`regex` or `file_exists`). A skill with no file stays Not tested yet.

**What the labels are worth.** "What it can touch" is read from the text of the files, not enforced. The hidden-instruction
patterns are a first net; the second reader and the no-tools trial are what hold. The trial process carries one credential,
the model sign-in, and its AI has no tool that runs commands, writes or goes online.

**Never automatic.** The daily check records a candidate. Only skills with a test file are tried; when the pack has none,
the result is `waiting_untested`: it passed the access, hidden-words and second-reader checks and nothing was run. Nothing is installed, updated or removed. Its timer is off
(`routine.daily.json`). Pinning with `use` or `back` changes the pin only; the next install is what changes a machine.

**Overlaps** (`overlaps.json`) is a suggestion. Nothing has been paused or removed.
