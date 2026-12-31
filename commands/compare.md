---
description: Compare old with new (model, instructions, branch or screen) and get one plain verdict before anything changes.
---

The founder wants to compare: $ARGUMENTS

Use `bin/compare` in the unleashed-superpowers checkout (details: `compare/README.md`).

1. `bin/compare list`, then pick the eval (or `page` for a screen). Work out the old side (today's) and the new side.
2. Real model runs cost money: keep `--cap 1` unless told otherwise, and run under `vault run --keys BEDROCK_API_KEY,ANTHROPIC_API_KEY --`.
   No keys here: say so, and give the exact line to run on the server. Never present a `--recorded` run as a quality result.
3. Reply with the verdict word, the worst two examples that got worse, what it cost, and the path to `report.html`.
4. Change nothing: no merge, no model swap, no deploy. The founder decides.
