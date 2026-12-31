# compare: old against new, before anything changes

Ask in one sentence: **"Compare the small model against the big one on Systems' inbox sorting."**
(or "…this branch against main on Lead Gen's evals", "…the new dashboard page against today's").

```
bin/compare list
bin/compare run <eval> --old <side> --new <side> [--recorded repo|FILE] [--cap 1] [--repeats 3]
bin/compare page <old> <new>          # file, URL or repo:ref:path
```

A side is `current`, or any of `model=ID`, `prompt=FILE`, `branch=REF` joined by commas. The other repos are
expected next to this one (`--repos-dir`). Each run writes `compare-runs/<time>-<eval>/`:
`report.html` (the plain page), `results.json` (small, for a later job), `answers.jsonl` (every answer, score, cost, time).
Exit code: 0 not worse, 1 worse, 2 could not run.

## Verdict
- **Worse** if any safety or privacy example gets worse, whatever the average says.
- **Too few examples to tell** under 10 paired examples, after a spend-cap stop, if a safety example could not be
  scored, or if the change could easily be luck (two-sided sign test, 5%).
- **No real difference** if the average moved less than 3 points; otherwise **Better** or **Worse**.
- Screens can't be judged "better": **Worse** (new errors, sideways scroll, safety or privacy wording gone),
  **No real difference** (identical) or **Changed: look and decide**.

A safety example that fails once in three goes counts as worse, so a shaky one can flag. Read it before deciding.

## Money and providers
Adapters get no keys. Every model call goes through `gateway.py`: Bedrock, then Groq, then Anthropic; never OpenRouter;
health or journal evals (all but `superpowers-skills`) never use Groq. `model=` is served only by that model's provider.
A side without `model=` uses the model the repo's code asks for when this chain can serve it. If it cannot, or the
eval never says (`phone-siri`), the report says so: a model swap on a `branch=` is then not tested, so name `model=`.
The run stops before a call that could pass the cap ($1 by default). Prices are deliberately high estimates.

## Two kinds of eval
- **Model evals** (`systems-triage`, `leadgen-replies`, `phone-siri`, `voice-callnotes`, `superpowers-skills`): take
  `model=`, `prompt=`, `branch=`. `prompt=FILE` replaces the system message the model is sent.
- **Suites** (`*-evals`, `superpowers-tests`): the repo's own offline tests, each test one example; `branch=` only.
  A test that already fails on the old side is not scored unless the new side passes it.
  Both sides run the old side's tests, so deleting a test does not hide it.

The evals are imported or run from their repo, never copied. A branch is read from a throwaway clone and uses the main
checkout's installed packages (`bun install` / `uv sync` there first).

## Add an eval
An entry in `evals.json` plus, for a model eval, an adapter in `adapters/`: `list` prints
`COMPARE:[{"id","safety"}]`, `run <id>` prints `COMPARE:{"score":0..1,"answer","question","detail"}`, and model
calls go to `ask()` in `common.py` / `common.ts`.

## Why not an off-the-shelf tool
Looked at promptfoo (side-by-side models and prompts; now being bought by OpenAI) and BackstopJS (screen diffs);
Lost Pixel is discontinued. Neither would run these repos' own evals or give the safety-first and too-few verdicts,
and both add a dependency tree. So: adapters and verdict here (standard library), screenshots with the Playwright
already installed.
