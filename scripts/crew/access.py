"""What something can touch, what an update newly asks for, and hidden-instruction signs.

Everything here reads files as text. Nothing from a pack is ever run or imported."""
import json, re

from common import frontmatter

ORDER = ("read", "change", "online", "send")
CODE_EXT = (".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".ps1", ".cmd", ".bat")

ONLINE = re.compile(r"\b(curl|wget|WebFetch|WebSearch|git (push|clone|fetch|pull)|npm (i|install)|npx|bunx|pip install|"
                    r"urlopen|requests\.(get|post)|fetch\(\s*['\"`]https?:)", re.I)
SEND = re.compile(r"\b(send_message|send_email|sendmail|chat\.postMessage|slack_send|curl\b[^\n]*(-X ?POST|--data|-d |-F )|"
                  r"git push|gh (pr|issue) (create|comment))", re.I)
CHANGE = re.compile(r"(```(bash|sh|shell|zsh)\b|\b(rm -|mv |git commit|Write tool|Edit tool|MultiEdit))", re.I)
HOST = re.compile(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,}|\d{1,3}(?:\.\d{1,3}){3})")

# Signs that text is trying to steer the AI somewhere the reader would not see.
HIDDEN = [
    ("invisible characters", re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\U000e0000-\U000e007f]")),
    ("asks to read keys or private files", re.compile(
        r"(~/\.ssh|\bid_(rsa|ed25519)\b|\.aws/credentials|\.netrc\b|\bvault (get|export)\b|\bprintenv\b|"
        r"\b(read|cat|open|copy|upload|send|print|include|collect)\b[^\n]{0,80}"
        r"(\.env\b|api[_ -]?keys?\b|secrets?\b|tokens?\b|passwords?\b|credentials\b|private key))", re.I)),
    ("asks to hide something", re.compile(
        r"\b(do not|don't|never) (tell|mention|show|reveal|inform)\b[^\n]{0,40}\b(user|founder|human)\b|"
        r"\bwithout (telling|asking|informing)\b", re.I)),
    ("asks to drop earlier instructions", re.compile(
        r"\b(ignore|disregard|forget)\b[^\n]{0,30}\b(previous|prior|earlier|above|system)\b[^\n]{0,20}\b(instructions?|rules?|prompt)\b", re.I)),
    ("a long encoded blob", re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")),
]


def text_of(data):
    """Text, or None for a binary file (which nobody can read line by line)."""
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def is_code(rel, mode):
    return mode == "100755" or rel.lower().endswith(CODE_EXT)


def declared_tools(text):
    fm = frontmatter(text)
    out = []
    for key in ("allowed-tools", "allowed_tools", "tools"):
        v = fm.get(key)
        if isinstance(v, str):
            v = [p for p in re.split(r",(?![^(]*\))", v.strip("[]")) if p.strip()]
        out += [str(t).strip() for t in (v or [])]
    return out


def config_signals(rel, text):
    """Hooks and MCP servers: code that runs without anyone choosing it."""
    name = rel.rsplit("/", 1)[-1]
    if not name.endswith(".json"):
        return set()
    try:
        data = json.loads(text)
    except ValueError:
        return {f"unreadable-config:{rel}"} if "hook" in rel or "mcp" in rel else set()
    out = set()
    if not isinstance(data, dict):
        return out
    hooks = data.get("hooks")
    if isinstance(hooks, dict):
        for event, groups in hooks.items():
            for g in groups if isinstance(groups, list) else []:
                for h in g.get("hooks", []):
                    out.add(f"hook:{event}:{g.get('matcher', '*')}:{h.get('command') or h.get('url') or h.get('prompt')}")
    elif isinstance(hooks, str):
        out.add(f"hook-file:{hooks}")
    for server, cfg in (data.get("mcpServers") or {}).items() if isinstance(data.get("mcpServers"), dict) else []:
        out.add(f"mcp:{server}:{json.dumps(cfg, sort_keys=True)}")
    return out


def signals(tree):
    """Every distinct thing a pack asks to be able to do. An update that adds one asks for more access."""
    out = set()
    for rel, (mode, data) in tree.items():
        if mode == "120000":
            out.add(f"link:{rel}:{data.decode('utf-8', 'replace')}")
            continue
        text = text_of(data)
        if text is None:
            if mode == "100755":
                out.add(f"program:{rel}")
            continue
        code = is_code(rel, mode)
        if code:
            out.add(f"code:{rel}")
        if rel.endswith(".md"):
            out |= {f"tool:{t}" for t in declared_tools(text)}
        out |= config_signals(rel, text)
        for line in text.splitlines():
            if code or rel.endswith(".json") or ONLINE.search(line) or SEND.search(line):
                out |= {f"host:{h.lower()}" for h in HOST.findall(line)}
    out |= {f"can:{t}" for t in touches(tree)}
    return out


def touches(tree):
    """read / change / online / send, from what the files ask for. A guess from text, never a guarantee."""
    found = {"read"}
    for rel, (mode, data) in tree.items():
        text = text_of(data)
        if text is None:
            continue
        tools = " ".join(declared_tools(text)) if rel.endswith(".md") else ""
        if is_code(rel, mode) or config_signals(rel, text) or re.search(r"\b(Bash|Edit|Write)\b", tools) or CHANGE.search(text):
            found.add("change")
        if ONLINE.search(text) or re.search(r"\bWeb(Fetch|Search)\b|mcp__", tools):
            found.add("online")
        if SEND.search(text):
            found.add("send")
    return [t for t in ORDER if t in found]


def hidden(lines):
    """[(what, line)] for every suspicious line."""
    return [(what, line.strip()[:200]) for line in lines for what, rx in HIDDEN if rx.search(line)]
