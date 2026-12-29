#!/usr/bin/env python3
"""Test a corrected rule against the old wording and keep the winner.

  python3 scripts/rule_test.py <id | case.json> [--repeats 3] [--apply] [--json]

Case file (docs/learning/rule-tests/<id>.json):
  {"home": "cloud-kit/rules/x.md", "old": "old rule text or empty", "new": "new rule text",
   "cases": [{"prompt": "...", "must": ["regex"], "must_not": ["regex"]}]}

Each case is answered --repeats times under each wording by ONE provider (so the comparison is fair):
AWS Bedrock, then Groq, then Anthropic Haiku (the repo's LLM rule; no other provider). A provider that
fails restarts the whole run on the next one. No key, or every provider failing: "unchecked", never a guess.
Winner: more passes. A tie counts as the old wording, unless the new one is shorter or there was no old one.
--apply writes the winner into the case's home file. A tie never puts the old wording back: it proves
nothing against a correction that is already in the file.

Exit: 0 decided, 1 both fail every case, 2 bad case file, 3 unchecked. Standard library only.
Groq never gets health or journal content, so don't put any in a case.
"""
import argparse, json, os, re, sys, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "docs", "learning", "rule-tests")
# (name, key variable, url, model, extra request fields)
PROVIDERS = [
    ("bedrock", "BEDROCK_API_KEY", "https://bedrock-runtime.eu-west-2.amazonaws.com/openai/v1/chat/completions",
     "openai.gpt-oss-20b-1:0", {"include_reasoning": False}),
    ("groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-20b", {}),
    ("anthropic", "ANTHROPIC_API_KEY", "https://api.anthropic.com/v1/chat/completions", "claude-haiku-5-5", {}),
]
REASONING = re.compile(r"^\s*<(reasoning|think)>.*?</\1>", re.S)


class ProviderError(Exception):
    pass


def http(url, headers, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def ask(provider, key, rule, prompt, transport=http):
    name, _, url, model, extra = provider
    system = "You are a coding agent talking to your user. Answer as you would in the chat."
    if rule:
        system += "\nFollow this rule:\n" + rule
    body = {"model": model, "max_tokens": 4000, **extra,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "rule-test"}
    try:
        choice = transport(url, headers, body)["choices"][0]
        text = REASONING.sub("", choice["message"]["content"] or "").strip()
    except urllib.error.HTTPError as e:
        raise ProviderError(f"{name}: HTTP {e.code}")
    except Exception as e:  # never echo the request: it carries the key
        raise ProviderError(f"{name}: {type(e).__name__}")
    if not text or choice.get("finish_reason") == "length":
        raise ProviderError(f"{name}: empty or cut-off reply")
    return text


def passes(case, reply):
    flags = re.I | re.M
    return all(re.search(p, reply, flags) for p in case.get("must", [])) and \
        not any(re.search(p, reply, flags) for p in case.get("must_not", []))


def validate(spec):
    if not isinstance(spec, dict) or not str(spec.get("new", "")).strip():
        raise ValueError("needs a non-empty 'new' rule text")
    if not isinstance(spec.get("old", ""), str):
        raise ValueError("'old' must be text (empty if there was no rule)")
    cases = spec.get("cases")
    if not cases or not isinstance(cases, list):
        raise ValueError("needs at least one case")
    for c in cases:
        if not c.get("prompt") or not (c.get("must") or c.get("must_not")):
            raise ValueError("each case needs a 'prompt' and 'must' or 'must_not'")
        for p in c.get("must", []) + c.get("must_not", []):
            re.compile(p)


def decide(old, new, old_score, new_score):
    if not old_score and not new_score:
        return "neither"
    if new_score != old_score:
        return "new" if new_score > old_score else "old"
    return "new" if not old or len(new) < len(old) else "old"


def run(spec, repeats=3, env=None, transport=http):
    validate(spec)
    env = os.environ if env is None else env
    old, new, tried = spec.get("old", ""), spec["new"], []
    for hop, provider in enumerate(PROVIDERS, 1):
        key = env.get(provider[1])
        if not key:
            continue
        try:
            scores = {v: sum(passes(c, ask(provider, key, rule, c["prompt"], transport))
                             for c in spec["cases"] for _ in range(repeats))
                      for v, rule in (("old", old), ("new", new))}
        except ProviderError as e:
            tried.append(str(e))
            print(f"rule-test: {e}; trying the next provider", file=sys.stderr)
            continue
        print(f"rule-test: provider={provider[0]} model={provider[3]} hop={hop}", file=sys.stderr)
        return {"verdict": decide(old, new, scores["old"], scores["new"]), "old": scores["old"], "new": scores["new"],
                "total": len(spec["cases"]) * repeats, "provider": provider[0], "model": provider[3]}
    return {"verdict": "unchecked", "reason": "; ".join(tried) or "no provider key set"}


def apply(spec, verdict, root=ROOT):
    """Put the winning text in the home file. Returns True if the file changed."""
    if verdict not in ("old", "new") or not spec.get("home"):
        return False
    path = os.path.realpath(os.path.join(root, spec["home"]))
    if not path.startswith(os.path.realpath(root) + os.sep):
        raise ValueError("'home' must be inside the repo")
    win, lose = spec.get(verdict, ""), spec.get("new" if verdict == "old" else "old", "")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    # One whole line only, so a short losing text can't match inside the winner or another rule.
    lines = text.split("\n")
    # An empty winner (a brand-new rule doing worse) is reported, never auto-deleted: a correction stays in force.
    if not win or win in lines or not lose or lose not in lines:
        return False
    i = lines.index(lose)
    lines[i] = win
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return True


def main(argv=None, env=None, transport=http):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("case", help="correction id or path to a case file")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    path = a.case if a.case.endswith(".json") else os.path.join(CASES, a.case + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
        result = run(spec, max(1, a.repeats), env, transport)
        tie = result["verdict"] == "old" and result["old"] == result["new"]
        if a.apply:
            result["changed"] = False if tie else apply(spec, result["verdict"])
    except (OSError, ValueError, re.error) as e:
        print(f"rule-test: bad case: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(result))
    elif result["verdict"] == "unchecked":
        print(f"unchecked: {result['reason']}. Neither wording was tested.")
    else:
        keep = {"old": "keep the OLD wording", "new": "keep the NEW wording",
                "neither": "both failed every case: rewrite the rule"}[result["verdict"]]
        if tie:
            keep = "a tie, so the test can't tell them apart: file left as it is, write a sharper case"
        print(f"old {result['old']}/{result['total']}, new {result['new']}/{result['total']} "
              f"({result['provider']}): {keep}" + (" (file updated)" if result.get("changed") else ""))
    return {"unchecked": 3, "neither": 1}.get(result["verdict"], 0)


if __name__ == "__main__":
    sys.exit(main())
