# Share every setup change through unleashed-superpowers

- A session that changes how Claude works (rule, hook, skill, command, output style, correction check or a fix to one) ships a shareable copy to `UnleashedPPOS/unleashed-superpowers` in the same job.
- Then run the release steps in skill `rule-details` (where each thing goes, manifest, version, README, validate, PR, /ship-check, merge).
- Strip anything personal first: secrets, phone numbers, customer names, private hosts, vault key names. Infrastructure-only rules stay in `~/.claude/rules/`.
- Not shareable: the vault, memory files, handoffs, project-specific CLAUDE.md content.
