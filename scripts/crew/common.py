"""Shared bits for the crew register, the four tests and the daily check. Standard library + PyYAML."""
import hashlib, json, os, re
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CREW = os.path.join(ROOT, "crew")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def read_tree(path):
    """{relative path: (mode, bytes)} for a file or a folder. Symlinks are recorded, never followed."""
    out = {}
    if os.path.isfile(path):
        files = [(os.path.basename(path), path)]
    else:
        files = []
        for base, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
            for n in sorted(names + [d for d in dirs if os.path.islink(os.path.join(base, d))]):
                full = os.path.join(base, n)
                files.append((os.path.relpath(full, path), full))
    for rel, full in files:
        if os.path.islink(full):
            out[rel] = ("120000", os.readlink(full).encode())
            continue
        with open(full, "rb") as f:
            out[rel] = ("100755" if os.access(full, os.X_OK) else "100644", f.read())
    return out


def version_of(tree):
    """The exact version: a fingerprint of every byte, name and mode."""
    h = hashlib.sha256()
    for rel in sorted(tree):
        mode, data = tree[rel]
        h.update(f"{rel}\0{mode}\0{len(data)}\0".encode() + data)
    return h.hexdigest()[:12]


def frontmatter(text):
    m = re.match(r"\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", text, re.S)
    if not m:
        return {}
    try:
        import yaml
        data = yaml.safe_load(m.group(1))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return dict(re.findall(r"^([\w-]+):\s*(.*)$", m.group(1), re.M))


def first_sentence(text, limit=160):
    text = " ".join(str(text or "").split()).strip("\"' ")
    text = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"
