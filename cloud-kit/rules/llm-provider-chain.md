# LLM providers (HARD RULE)

- OpenRouter is reserved for the live Unleashed OS mobile app and the backend functions it calls. Nothing else (tests, evals, probes, replays, local dev, dev-key runs, scripts, agents, routines, other products). `correction-checks.py` blocks OpenRouter calls and keys outside the OS repos ✓.
- In the OS app OpenRouter may be first hop only if every call fails over instantly to Bedrock → Groq → Anthropic on refusal, timeout or empty reply, covered by tests. No new OS feature without that fallback.
- Everything else uses the chain AWS Bedrock (OpenAI-compatible) → Groq → Anthropic Haiku, failing over on any non-2xx, timeout or empty reply; a missing key skips the provider. OpenRouter only as an opt-in last hop (`LLM_ALLOW_OPENROUTER=1`). Groq never gets health or journal content.
- Never Cerebras, Fireworks, DeepSeek direct or Gemini ✓. Never change an embeddings model; embeddings already on OpenRouter stay there and get reported.
- Pick the cheapest model that passes the job's eval; log provider, model and hop on every call.
- Before adding or changing any LLM call, check which provider it hits. A non-OS caller on OpenRouter: move or switch it off, and report it.
- Detail (endpoints, model ids, quirks, evals, spend checks, migration): skill `llm-provider-chain`.
