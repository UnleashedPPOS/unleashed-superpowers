# Test accounts and fixtures: reuse, never recreate (HARD RULE)

- Credentials: vault `TEST_<PROJECT>_<ROLE>_EMAIL` / `_PASSWORD`; registry: memory `reference-test-accounts` (never passwords). Emails `qa+<project>-<role>@unleashed.vision`, never personal ones.
- Before any QA, smoke test, e2e run or browser check, use a fitting existing account. Create one only when none fits, and save it to vault and registry that turn. One per project and role, never throwaway accounts per run.
- Need a clean state: reset the account's data (script or SQL), don't make a new account.
- Never delete, soft-delete or "clean up" a registered test account ✓.
- Never put test passwords in chat, commits or PR bodies ✓.
- Fixtures and seed data live in each repo: extend, don't regenerate. Detail: skill `rule-details`.
