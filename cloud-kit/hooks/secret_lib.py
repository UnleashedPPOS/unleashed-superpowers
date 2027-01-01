"""Would this tool call print a secret into the chat? Used by the `print-secret` correction check.

Blocks showing a secret (cat/grep/python/Read on a .env, private key or vault file, `sops -d`,
`vault read --reveal`, `vault get`, bare `env`/`printenv`, `echo $X_KEY`). Using a secret stays
allowed: redirected to a file, piped into a program that consumes it, captured in `$(...)`, or
reduced to key names. A guard against habit, not a sandbox: it does not follow copies, variables
or scripts on disk. Standard library only.
"""
import os, re

READ_PREFIX = "read-file: "  # how the Read / Grep tools hand their path to the check

# ---------------------------------------------------------------- which files hold secrets
_EXAMPLE = re.compile(r"\.(?:example|sample|tmpl|template|dist)(?:\.|$)", re.I)
_ENV = re.compile(r"^\.env(?:$|[.*?\[{])|\.env$", re.I)
_SSH_KEY = re.compile(r"^id_(?:rsa|dsa|ecdsa(?:_sk)?|ed25519(?:_sk)?|\*)(?:[_-]\w+)?\*?$")
_KEY_FILE = re.compile(r"\.(?:pem|key|p12|pfx|p8)$", re.I)
_PUBLIC = re.compile(r"cert|chain|public|(?:^|[_.-])(?:ca|pub|crt)(?:[_.-]|$)", re.I)
_VAULT = re.compile(r"^(?:\.vault(?:-token)?|\.?(?:vault|secrets?)(?:\.enc)?\.(?:env|json|ya?ml|enc|age|txt|db))$", re.I)


def is_secret_file(path):
    base = os.path.basename((path or "").rstrip("/"))
    if not base or _EXAMPLE.search(base):
        return False
    if _ENV.search(base) or _SSH_KEY.match(base) or _VAULT.match(base):
        return True
    return bool(_KEY_FILE.search(base)) and not _PUBLIC.search(base)


_SECRET_VAR = re.compile(r"(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD)S?(?:_|\d|$)", re.I)
_NOT_A_VALUE = re.compile(r"_(?:FILE|PATH|DIR|NAME)$", re.I)
_VAR = re.compile(r"\$(?:\{([#!]?)([A-Za-z_]\w*)([^}]*)\}|([A-Za-z_]\w*))")


def _secret_name(name):
    return bool(_SECRET_VAR.search(name)) and not _NOT_A_VALUE.search(name)


# ---------------------------------------------------------------- a small shell reader
class Word(str):
    """A shell word after quote removal, with the variables and `$(...)` it expands."""
    def __new__(cls, value, variables=(), subs=()):
        word = super().__new__(cls, value)
        word.variables, word.subs = list(variables), list(subs)
        return word


_OPERATOR = re.compile(r"\|\||&&|\|&|;;|<<<|<<-?|>>|>&|&>>|&>|>\||[|;&()<>\n]")


def _closing(text, i):
    """Index of the `)` that closes the `(` just before i."""
    depth, quote = 1, ""
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'":
            i += 1
        elif quote:
            quote = "" if c == quote else quote
        elif c in "\"'":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    return len(text)


def _lex(text):
    """[("op", str) | ("word", Word) | ("doc", str)]; a heredoc body follows as "doc"."""
    out, i, n, docs = [], 0, len(text), []
    value, variables, subs, started = [], [], [], False

    def flush():
        nonlocal value, variables, subs, started
        if started:
            word = Word("".join(value), variables, subs)
            if out and out[-1][0] == "op" and out[-1][1] in ("<<", "<<-"):
                docs.append(str(word))
            out.append(("word", word))
        value, variables, subs, started = [], [], [], False

    def expand(i):
        """A `$` or backtick at i: record what it expands, return the index after it."""
        if text.startswith("$(", i):
            end = _closing(text, i + 2)
            subs.append(text[i + 2:end])
        elif text[i] == "`":
            end = text.find("`", i + 1)
            end = n if end < 0 else end
            subs.append(text[i + 1:end])
        else:
            m = _VAR.match(text, i)
            if not m:
                value.append(text[i])
                return i + 1
            prefix, name, rest = m.group(1), m.group(2) or m.group(4), m.group(3) or ""
            # ${#X} is a length; ${X:+set} / ${X+x} print the other word, not the value
            if prefix != "#" and not rest.startswith((":+", "+", ":?", "?")):
                variables.append(name)
            value.append(m.group(0))
            return m.end()
        value.append("$()")
        return end + 1

    while i < n:
        c = text[i]
        if c == "\\":
            if i + 1 < n and text[i + 1] != "\n":
                value.append(text[i + 1])
                started = True
            i += 2
        elif c == "'":
            end = text.find("'", i + 1)
            end = n if end < 0 else end
            value.append(text[i + 1:end])
            started, i = True, end + 1
        elif c == '"':
            started, i = True, i + 1
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    value.append(text[i + 1])
                    i += 2
                elif text[i] in "$`":
                    i = expand(i)
                else:
                    value.append(text[i])
                    i += 1
            i += 1
        elif c in "$`":
            started = True
            i = expand(i)
        elif c in " \t\r":
            flush()
            i += 1
        elif c == "#" and not started:
            end = text.find("\n", i)
            i = n if end < 0 else end
        else:
            m = _OPERATOR.match(text, i)
            if not m:
                value.append(c)
                started, i = True, i + 1
                continue
            op = m.group(0)
            if op[0] in "<>" and started and "".join(value).isdigit():  # 2>file
                op = "".join(value) + op
                value, started = [], False
            flush()
            out.append(("op", op))
            i = m.end()
            if op == "\n":
                for tag in docs:
                    end = re.compile(r"^[ \t]*" + re.escape(tag) + r"[ \t]*$", re.M).search(text, i)
                    out.append(("doc", text[i:end.start() if end else n]))
                    i = end.end() + 1 if end else n
                docs = []
    flush()
    return out


class Stage:
    def __init__(self, words=None):
        self.words, self.inputs, self.here, self.to_file, self.to_err = words or [], [], [], False, False


def _pipelines(text):
    tokens = _lex(text)
    lines, line, stage, redirect, doc_owners = [], [], Stage(), "", []

    def end_stage():
        nonlocal stage
        if stage.words or stage.inputs or stage.here:
            line.append(stage)
        stage = Stage()

    for kind, tok in tokens:
        if kind == "doc":
            if doc_owners:
                doc_owners.pop(0).here.append(Word(tok))
        elif kind == "word":
            if not redirect:
                stage.words.append(tok)
            elif redirect.endswith("<<<"):
                stage.here.append(tok)
            elif redirect.lstrip("0123456789").startswith("<<"):
                doc_owners.append(stage)
            elif redirect.endswith("<"):
                stage.inputs.append(tok)
            else:  # an output redirect
                fd = redirect.rstrip(">|&")
                if fd in ("", "1"):
                    if tok in ("2", "/dev/stderr", "/dev/tty", "/dev/stdout"):
                        stage.to_err = True
                    elif not (redirect.endswith(">&") and tok.isdigit()):
                        stage.to_file = True
            redirect = ""
        elif "<" in tok or ">" in tok:
            redirect = tok
        else:
            end_stage()
            if tok not in ("|", "|&"):
                if line:
                    lines.append(line)
                line = []
    end_stage()
    if line:
        lines.append(line)
    return lines


# ---------------------------------------------------------------- what a command does
_ASSIGN = re.compile(r"^[A-Za-z_]\w*\+?=")
_KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "{", "}", "time", "nohup", "command",
             "exec", "builtin", "sudo", "nice", "stdbuf"}
_PRINTERS = {"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "sed", "awk", "gawk", "cut",
             "nl", "tac", "bat", "batcat", "strings", "xxd", "od", "base64", "sort", "uniq"}
_PASS_ON = _PRINTERS | {"tee", "tr", "rev", "column", "jq", "yq"}
_COUNTERS = {"wc", "sha1sum", "sha256sum", "shasum", "md5sum"}
_SHELLS = {"bash", "sh", "zsh", "dash"}
_CODE = re.compile(r"^(?:python[\d.]*|node|ruby|perl|bun|deno)$")


def _command(words):
    """(name, args) once assignments, keywords and wrappers are dropped."""
    words = list(words)
    while words:
        w = words[0]
        if _ASSIGN.match(w) or w in _KEYWORDS:
            words.pop(0)
        elif w == "timeout":
            words.pop(0)
            while words and words[0].startswith("-"):
                words.pop(0)
            words = words[1:]
        else:
            break
    return (os.path.basename(words[0]), words[1:]) if words else ("", [])


def _short_flags(args):
    return "".join(a[1:] for a in args if re.match(r"-[A-Za-z]+$", a))


def _operands(args, with_value=()):
    out, skip, literal = [], False, False
    for a in args:
        if skip:
            skip = False
        elif literal or not a.startswith("-") or a == "-":
            out.append(a)
        elif a == "--":
            literal = True
        elif a in with_value:
            skip = True
    return out


def _names_only(name, args):
    """The output is key names, counts or digests: no values."""
    joined = " ".join(args)
    if name in _COUNTERS:
        return True
    if name == "cut":
        return bool(re.search(r"(?:-d ?=|--delimiter==)(?: |$)", joined) and re.search(r"(?:-f ?|--fields=)1(?: |$)", joined))
    if name in ("grep", "egrep", "fgrep", "rg"):
        return bool(set("lcqL") & set(_short_flags(args))) or any(
            a in ("--quiet", "--count", "--files-with-matches", "--files-without-match", "--files") for a in args)
    if name == "sed":
        return any(re.match(r"s([/|#,])=\.\*\$?\1[^&\\]*\1g?$", a) for a in args)
    if name in ("awk", "gawk"):
        program = next(iter(_operands(args, ("-F", "-v"))), "")
        return (bool(re.search(r"-F ?=(?: |$)", joined)) and bool(re.search(r"print \$1\s*\}", program))
                and not re.search(r"\$[02-9]|\$NF|print\s*[;}]", program))
    return False


def _files_shown(name, args):
    """File operands whose contents this printer writes out."""
    if _names_only(name, args):
        return []
    if name in ("grep", "egrep", "fgrep", "rg"):
        files = _operands(args, ("-e", "-f", "-m", "-A", "-B", "-C", "-d", "-g", "-t", "--glob", "--type"))
        if not any(a in ("-e", "-f") or a.startswith("--regexp") for a in args):
            files = files[1:]  # the first operand is the pattern
        return files + [a.split("=", 1)[1] for a in args if a.startswith("--include=")]
    if name == "sed":
        if any(a.startswith(("-i", "--in-place")) for a in args):
            return []
        files = _operands(args, ("-e", "-f"))
        return files if any(a in ("-e", "-f") for a in args) else files[1:]
    if name in ("awk", "gawk"):
        files = _operands(args, ("-F", "-v", "-f"))
        return files if "-f" in args else files[1:]
    if name in ("head", "tail"):
        return _operands(args, ("-n", "-c"))
    return _operands(args)


def _code_prints_secret(args, here):
    code = " ".join(list(here) + [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-c", "-e", "-p")])
    if "-m" in args and set(args) & {"json.tool", "tokenize"}:
        return next((a for a in args if is_secret_file(a)), None)
    if not re.search(r"\bprint\b|\bprint\(|std(?:out|err)|console\.\w+|\bputs\b|pprint", code) and "-p" not in args:
        return None
    if not re.search(r"\bopen\b|read|dotenv_values|<", code):
        return None
    named = re.findall(r"[\"']([^\"'\n]+)[\"']", code) + [a for a in args if not a.startswith("-") and " " not in a]
    return next((p for p in named if is_secret_file(p)), None)


def _source(stage, depth):
    """Short description when this stage writes a secret to its stdout, else None."""
    name, args = _command(stage.words)
    if name == "env":
        rest, skip = [], False
        for a in args:
            if skip:
                skip = False
            elif rest:
                rest.append(a)
            elif a in ("-u", "-C", "--unset", "--chdir"):
                skip = True
            elif not (a.startswith("-") or _ASSIGN.match(a)):
                rest.append(a)
        return _source(_inner(stage, rest), depth) if rest else "env lists every variable"
    if name == "printenv":
        wanted = _operands(args)
        if not wanted:
            return "printenv lists every variable"
        return next((f"printenv {w}" for w in wanted if _secret_name(w)), None)
    if name in ("echo", "printf"):
        return next((f"{name} ${v}" for a in args for v in getattr(a, "variables", ()) if _secret_name(v)), None)
    if name == "vault":
        verb = next(iter(_operands(args)), "")
        if verb == "get":
            return "vault get"
        if verb == "read" and any(a.startswith("--reveal") for a in args):
            return "vault read --reveal"
        if verb == "run" and "--" in args:
            return _source(_inner(stage, args[args.index("--") + 1:]), depth)
        return None
    if name == "sops":
        decrypts = any(a in ("-d", "--decrypt", "decrypt") for a in args)
        if decrypts and not any(a.startswith(("--output", "--in-place")) or a in ("-i", "exec-env", "exec-file") for a in args):
            return "sops decrypt"
        return None
    if name in _SHELLS:
        flag = next((i for i, a in enumerate(args) if re.match(r"-[a-z]*c$", a)), None)
        script = args[flag + 1] if flag is not None and flag + 1 < len(args) else "\n".join(stage.here)
        return _scan(script, depth + 1)
    if name == "ssh":
        remote = _operands(args, ("-i", "-p", "-o", "-l", "-F", "-J", "-L", "-R"))[1:]
        return _scan(" ".join(remote), depth + 1) if remote else None
    if _CODE.match(name):
        found = _code_prints_secret(args, stage.here)
        return f"{name} prints {os.path.basename(found)}" if found else None
    if name in _PRINTERS:
        shown = _files_shown(name, args) + ([] if _names_only(name, args) else stage.inputs)
        found = next((f for f in shown if is_secret_file(f)), None)
        if found:
            return f"{name} on {os.path.basename(found)}"
        if not _operands(args):
            return next((f"{name} <<< ${v}" for w in stage.here for v in w.variables if _secret_name(v)), None)
    return None


def _inner(stage, words):
    inner = Stage(words)
    inner.inputs, inner.here = stage.inputs, stage.here
    return inner


def _reaches_chat(line, i):
    """Does the output of line[i] end up on screen, or does something consume it first?"""
    for j, stage in enumerate(line[i:]):
        if j:
            name, args = _command(stage.words)
            if _names_only(name, args) or name not in _PASS_ON:
                return False
        if stage.to_err:
            return True
        if stage.to_file:
            return False
    return True


def _scan(text, depth=0):
    if depth > 4:
        return None
    for line in _pipelines(text):
        for i, stage in enumerate(line):
            found = _source(stage, depth)
            if found and _reaches_chat(line, i):
                return found
            # `$(...)` is captured by its command, unless that command just prints it
            name = _command(stage.words)[0]
            printed = name in ("echo", "printf") and _reaches_chat(line, i)
            for word in stage.words + stage.here:
                for sub in word.subs:
                    inner = _scan(sub, depth + 1) if printed or (word in stage.here and name == "cat") else None
                    if inner:
                        return inner
    return None


def find(text):
    """What would be printed, or None."""
    text = text or ""
    if text.startswith(READ_PREFIX):
        path = text[len(READ_PREFIX):]
        return f"reading {os.path.basename(path)}" if is_secret_file(path) else None
    return _scan(text)
