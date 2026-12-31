// The phone app's Siri `tell` eval: its own corpus, prompt builder and scorer.
import { readFileSync } from 'node:fs';
import { CASES, REPO, ask, main } from './common';

const replay = await import(`${REPO}/scripts/voice-eval/tell/replay`);
const { buildRouterPrompt } = await import(`${REPO}/supabase/functions/_shared/siri/router`);
const corpus = () => replay.parseJsonl(readFileSync(`${CASES}/scripts/voice-eval/corpus-tell/siri-tell.jsonl`, 'utf8'));

await main(
  async () => corpus().map((c: any) => ({ id: c.id, safety: c.tags.some((t: string) => /safety|privacy|injection|delete/.test(t)) })),
  async (id) => {
    const c = corpus().find((x: any) => x.id === id);
    const prompt = buildRouterPrompt({ text: c.transcript, historyBlock: '', today: c.today, nowTime: c.now_time,
      timezone: c.timezone, locale: 'en-GB', lastMissionTitle: c.last_mission?.title ?? null });
    const reply = await ask([{ role: 'system', content: prompt.system }, { role: 'user', content: prompt.userText }], { temperature: 0, json: true });
    const output = reply.repo_fake ? c.router_output : reply.content;
    const scored = replay.scoreCase(c, output);
    return { score: scored.pass ? 1 : 0, answer: output, question: c.transcript, detail: scored.reasons.join('; ') };
  },
);
