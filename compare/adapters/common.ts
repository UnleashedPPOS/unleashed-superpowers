// The adapter contract for TypeScript repos: `list` prints the examples, `run <id>` prints one score.
export const REPO = process.env.COMPARE_REPO!;
export const CASES = process.env.COMPARE_CASES!;

export async function ask(messages: unknown, extra: Record<string, unknown> = {}): Promise<any> {
  const res = await fetch(process.env.COMPARE_GATEWAY!, { method: 'POST', body: JSON.stringify({ messages, ...extra }) });
  const body: any = await res.json();
  if (!res.ok) throw new Error(body.error ?? 'gateway refused');
  return body;
}

export async function main(list: () => Promise<unknown>, run: (id: string) => Promise<unknown>) {
  const [cmd, id] = process.argv.slice(2);
  console.log('COMPARE:' + JSON.stringify(cmd === 'list' ? await list() : await run(id)));
}
