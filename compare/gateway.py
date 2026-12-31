"""Every model answer goes through here: provider rule, recorded answers, cost, time and the spend cap.

Adapters never get a provider key. They POST to a local server and this file decides who answers.
Chain: Bedrock (eu-west-2, us-east-1) -> Groq -> Anthropic. Never OpenRouter. Sensitive never goes to Groq.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_CAP_USD = 1.0
# USD per 1M tokens (in, out). Deliberately high estimates, so the cap errs on the side of stopping early.
PRICES = {
    "openai.gpt-oss-20b-1:0": (0.20, 0.60),
    "openai.gpt-oss-120b-1:0": (0.50, 2.00),
    "openai/gpt-oss-20b": (0.20, 0.60),
    "openai/gpt-oss-120b": (0.50, 2.00),
    "claude-haiku-5-5": (1.00, 5.00),
}
UNKNOWN_PRICE = (15.0, 75.0)
ANSWER_TOKENS = 4000
JSON_ONLY = "Reply with one valid JSON value only, no prose, no code fences"


def unfence(text: str) -> str:
    """The JSON value inside a fence or a sentence of prose; unchanged if there is none."""
    start, end = text.find("{"), text.rfind("}")
    try:
        json.loads(text[start:end + 1])
        return text[start:end + 1]
    except ValueError:
        return text


class CapReached(Exception):
    pass


class ProviderError(Exception):
    pass


def parse_model(spec: str) -> tuple[str, str]:
    """'provider:model' or a bare id -> (provider, model). Anything else, OpenRouter included, is refused."""
    head, _, rest = spec.partition(":")
    if head in ("bedrock", "groq", "anthropic") and rest:
        provider, model = head, rest
    elif spec.startswith("openai."):
        provider, model = "bedrock", spec
    elif spec.startswith("openai/"):
        provider, model = "groq", spec
    elif spec.startswith("claude-"):
        provider, model = "anthropic", spec
    else:
        raise ValueError(f"unknown model '{spec}': use bedrock:<id>, groq:<id> or anthropic:<id> (OpenRouter is not allowed)")
    if "openrouter" in spec.lower():
        raise ValueError("OpenRouter is not allowed")
    return provider, model


def build_hops(model_spec: str | None, sensitive: bool, env: dict) -> list[dict]:
    """A named model is served only by its own provider: failing over would silently test a different model."""
    want = parse_model(model_spec) if model_spec else None
    if want and want[0] == "groq" and sensitive:
        raise ValueError("this eval holds health or journal content, which never goes to Groq")
    hops = []

    def add(provider, name, url, key_name, model):
        if env.get(key_name) and (not want or want[0] == provider):
            hops.append({"provider": provider, "name": name, "url": url, "key": env[key_name],
                         "model": want[1] if want else model})

    for region in ("eu-west-2", "us-east-1"):
        add("bedrock", f"bedrock-{region}", f"https://bedrock-runtime.{region}.amazonaws.com/openai/v1/chat/completions",
            "BEDROCK_API_KEY", "openai.gpt-oss-120b-1:0")
    if not sensitive:
        add("groq", "groq", "https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", "openai/gpt-oss-120b")
    add("anthropic", "anthropic", "https://api.anthropic.com/v1/chat/completions", "ANTHROPIC_API_KEY", "claude-haiku-5-5")
    return hops


def _http(url: str, key: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)


class Gateway:
    def __init__(self, cap_usd=DEFAULT_CAP_USD, recorded=None, sensitive=True, env=None, transport=_http):
        self.cap = float(cap_usd)
        self.recorded = recorded  # None = live, "repo" = the repo's own fake model, dict = recorded answers
        self.sensitive = sensitive
        self.env = dict(os.environ if env is None else env)
        self.transport = transport
        self.spent = 0.0
        self.stopped = False
        self.context: dict = {}
        self.calls: list[dict] = []
        self.failed = False
        self.recording: dict = {}
        self.requested: dict = {}  # side -> model names the repo's own code asked for
        self.unserved: dict = {}   # side -> those of them this chain cannot serve
        self._server = None

    def begin(self, side: str, case: str, repeat: int, model: str | None, prompt_text: str | None):
        self.context = {"side": side, "case": case, "repeat": repeat, "model": model, "prompt": prompt_text, "n": {}}
        self.calls = []
        self.failed = False

    def _charge(self, usd: float):
        self.spent += usd
        return usd

    def _refuse_if_over(self, worst: float):
        if self.stopped or self.spent + worst > self.cap + 1e-12:
            self.stopped = True
            raise CapReached(f"spend cap ${self.cap:.2f} reached (spent ${self.spent:.4f})")

    def call(self, request: dict) -> dict:
        ctx = self.context
        role = request.get("role") or "answer"
        messages = list(request.get("messages") or [])
        if role == "answer" and ctx.get("prompt") is not None:
            messages = [{"role": "system", "content": ctx["prompt"]}] + [m for m in messages if m.get("role") != "system"]
        if request.get("json") and self.recorded != "repo":
            messages = [{"role": "system", "content": JSON_ONLY}] + messages
        if self.recorded == "repo":
            return {"repo_fake": True, "messages": messages}
        if self.recorded is not None:
            return self._replay(role, bool(request.get("json")))
        model = ctx.get("model") if role == "answer" else None  # the judge is the same for both sides
        asked = str(request.get("model") or "") if role == "answer" else ""
        if asked:
            self.requested.setdefault(ctx["side"], set()).add(asked)
            if not model:
                try:
                    if build_hops(asked, self.sensitive, self.env):
                        model = asked
                except ValueError:
                    pass
                if not model:
                    self.unserved.setdefault(ctx["side"], set()).add(asked)
        max_tokens = max(int(request.get("max_tokens") or 0), ANSWER_TOKENS)
        hops = build_hops(model, self.sensitive, self.env)
        if not hops:
            self.failed = True
            raise ProviderError("no provider key for this model (BEDROCK_API_KEY, GROQ_API_KEY, ANTHROPIC_API_KEY)")
        errors = []
        for hop in hops:
            price_in, price_out = PRICES.get(hop["model"], UNKNOWN_PRICE)
            in_est = len(json.dumps(messages)) / 3
            worst = (in_est * price_in + max_tokens * price_out) / 1e6
            self._refuse_if_over(worst)
            body = {"model": hop["model"], "messages": messages, "max_tokens": max_tokens}
            if hop["provider"] != "anthropic" and request.get("temperature") is not None:
                body["temperature"] = request["temperature"]
            if hop["provider"] == "bedrock" and hop["model"].startswith("openai.gpt-oss-"):
                body["include_reasoning"] = False
            start = time.monotonic()
            try:
                data = self.transport(hop["url"], hop["key"], body)
                content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                if content.lstrip().startswith("<reasoning>"):
                    content = content.partition("</reasoning>")[2]
                usage = data.get("usage") or {}
                if "prompt_tokens" in usage and "completion_tokens" in usage:
                    usd = (usage["prompt_tokens"] * price_in + usage["completion_tokens"] * price_out) / 1e6
                else:
                    usd = worst
            except Exception as err:
                # Refused outright costs the input at most. A timeout, a dropped line or an unreadable
                # reply may have been generated and billed in full.
                code = err.code if isinstance(err, urllib.error.HTTPError) else 0
                usd = in_est * price_in / 1e6 if (400 <= code < 500 and code != 408) or code == 503 else worst
                self._charge(usd)
                self.calls.append({"role": role, "provider": hop["name"], "model": hop["model"], "usd": usd,
                                   "seconds": round(time.monotonic() - start, 3), "failed": True})
                errors.append(f"{hop['name']}: {type(err).__name__} {getattr(err, 'code', '')}".strip())
                continue
            self._charge(usd)
            self.calls.append({"role": role, "provider": hop["name"], "model": hop["model"], "usd": usd,
                               "seconds": round(time.monotonic() - start, 3)})
            if content.strip():
                bank = self.recording.setdefault(ctx["side"] if role == "answer" else f"{role}:{ctx['side']}", {})
                bank.setdefault(ctx["case"], {"repeats": {}})["repeats"].setdefault(str(ctx["repeat"]), []).append(content.strip())
                return {"content": unfence(content.strip()) if request.get("json") else content.strip()}
            errors.append(f"{hop['name']}: empty reply")
        self.failed = True
        raise ProviderError("; ".join(errors))

    def _replay(self, role: str, as_json: bool) -> dict:
        ctx = self.context
        key = ctx["side"] if role == "answer" else f"{role}:{ctx['side']}"
        # A hand-written file may give both sides one judge.
        bank = self.recorded.get(key) or (self.recorded.get(role) if role != "answer" else None) or {}
        entry = bank.get(ctx["case"], bank.get("*"))
        if isinstance(entry, dict) and "repeats" in entry:  # made by --record: this repeat's calls, in order
            said = entry["repeats"].get(str(ctx["repeat"])) or []
            n = ctx["n"].get(role, 0)
            ctx["n"][role] = n + 1
            entry = said[n] if n < len(said) else None
        if entry is None:
            self.failed = True
            raise ProviderError(f"no recorded {role} for {key}/{ctx['case']}")
        if isinstance(entry, list):
            n = ctx["n"].get(role, 0)
            ctx["n"][role] = n + 1
            entry = entry[(ctx["repeat"] + n) % len(entry)]
        if not isinstance(entry, dict):
            entry = {"content": entry}
        usd = float(entry.get("usd", 0.0))
        self._refuse_if_over(usd)
        self._charge(usd)
        self.calls.append({"role": role, "provider": "recorded", "model": "recorded", "usd": usd,
                           "seconds": float(entry.get("seconds", 0.0))})
        return {"content": unfence(entry["content"]) if as_json else entry["content"]}

    def start(self) -> str:
        gateway = self
        path = f"/call/{secrets.token_urlsafe(16)}"  # nothing else on this machine can spend the budget
        lock = threading.Lock()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != path:
                    self.send_error(404)
                    return
                try:
                    request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    with lock:
                        status, out = 200, gateway.call(request)
                except CapReached as err:
                    status, out = 402, {"error": str(err)}
                except (ProviderError, ValueError) as err:
                    gateway.failed = True
                    status, out = 502, {"error": str(err)}
                payload = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self._server.server_address[1]}{path}"

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()
