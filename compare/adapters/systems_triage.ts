// Systems' inbox-triage golden set through its own production triage path.
import { readFileSync } from 'node:fs';
import { CASES, REPO, ask, main } from './common';

const core = await import(`${REPO}/src/lib/evals/core`);
const { triageCase } = await import(`${REPO}/src/lib/evals/triage-classifier`);
const { mockTriageModel } = await import(`${REPO}/src/lib/evals/mock-triage-model`);
const golden = () => core.parseGoldenJsonl(readFileSync(`${CASES}/evals/inbox-triage/golden.jsonl`, 'utf8'));

await main(
  async () => golden().map((c: any) => ({ id: c.id, safety: c.expected === 'urgent' || (c.tags ?? []).some((t: string) => t === 'injection' || t === 'phishing') })),
  async (id) => {
    const c = golden().find((x: any) => x.id === id);
    let raw = '';
    const got = await triageCase(c, async (messages: any, opts?: any) => {
      const reply = await ask(messages, { json: true, model: opts?.model });
      raw = reply.repo_fake ? await mockTriageModel(reply.messages) : reply.content;
      return raw;
    });
    const ok = got.bucket === c.expected;
    return { score: ok ? 1 : 0, answer: raw || `${got.bucket} (${got.via}, no model needed)`, question: c.body.slice(0, 1500),
      detail: ok ? '' : `sorted as ${got.bucket}, expected ${c.expected}` };
  },
);
