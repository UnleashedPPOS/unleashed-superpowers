#!/usr/bin/env python3
"""Builds crew/register.json: every skill, command, helper, hook, tool and AI, in plain words.

  register.py --pack everything-claude-code=<folder> --pack superpowers=<folder> ...
  register.py            our own entries are rebuilt; outside entries are kept as last read

Outside packs are only read (never run, installed or changed)."""
import argparse, json, os, re, sys

import access
from common import CREW, ROOT, first_sentence, frontmatter, load, read_tree, save, version_of

OUT = os.path.join(CREW, "register.json")
OURS = "unleashed-superpowers"


def entry(pack, kind, name, path, plain, meta):
    tree = read_tree(path)
    text = access.text_of(tree[next((r for r in tree if r.endswith("SKILL.md")), sorted(tree)[0])][1]) or ""
    ours = pack == OURS
    words = plain.get(kind, {}).get(name)
    theirs = first_sentence(frontmatter(text).get("description"))
    touches = access.touches(tree)
    if kind == "hook":
        touches = sorted(set(touches) | {"change"}, key=access.ORDER.index)
    return {"id": f"{pack}:{name}" if kind == "skill" else f"{pack}:{kind}:{name}", "pack": pack, "kind": kind,
            "name": name, "does": words or theirs or "Not known", "words_from": "us" if words else "the maker",
            "maker": meta["maker"], "ours": ours, "licence": meta["licence"], "pack_version": meta["version"],
            "version": version_of(tree), "touches": touches}


def scan(pack, root, plain, meta):
    out = []
    skills = os.path.join(root, "skills")
    for n in sorted(os.listdir(skills)) if os.path.isdir(skills) else []:
        if os.path.isfile(os.path.join(skills, n, "SKILL.md")):
            out.append(entry(pack, "skill", n, os.path.join(skills, n), plain, meta))
    for kind, sub in (("command", "commands"), ("agent", "agents"), ("agent", "cloud-kit/agents")):
        d = os.path.join(root, sub)
        for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if n.endswith(".md"):
                out.append(entry(pack, kind, n[:-3], os.path.join(d, n), plain, meta))
    # Hooks: our script files; for others, what their hooks file declares.
    if pack == OURS:
        for sub in ("cloud-kit/hooks", "hooks"):
            for n in sorted(os.listdir(os.path.join(root, sub))):
                stem, ext = os.path.splitext(n)
                if ext in (".py", ".sh") and stem not in ("corrections_lib", "heavy_lib", "secret_lib"):
                    out.append(entry(pack, "hook", stem, os.path.join(root, sub, n), plain, meta))
    else:
        path = os.path.join(root, "hooks", "hooks.json")
        data = load(path, {}).get("hooks", {})
        for event in sorted(data) if isinstance(data, dict) else []:
            for i, group in enumerate(data[event]):
                e = entry(pack, "hook", f"{event.lower()}-{i + 1}", path, plain, meta)
                said = first_sentence(group.get("description"))
                e.update(does=said or f"Runs by itself at: {event}", words_from="the maker" if said else "us",
                         version=version_of({"g": ("100644", json.dumps(group, sort_keys=True).encode())}),
                         touches=["read", "change"])
                out.append(e)
    servers = load(os.path.join(root, ".mcp.json"), {}).get("mcpServers", {})
    for n, cfg in sorted(servers.items()):
        out.append({"id": f"{pack}:tool:{n}", "pack": pack, "kind": "tool", "name": n,
                    "does": "A connection to an outside tool that comes with this pack", "words_from": "us",
                    "maker": meta["maker"], "ours": False, "licence": meta["licence"], "pack_version": meta["version"],
                    "version": version_of({"c": ("100644", json.dumps(cfg, sort_keys=True).encode())}),
                    "touches": ["read", "online"]})
    return out


def fixed(plain):
    """Tools, AIs, and packs we know of but could not read from here."""
    def item(pack, kind, t, **extra):
        return {"id": f"{pack}:{t['name']}", "pack": pack, "kind": kind, "name": t["name"], "does": t["does"],
                "words_from": "us", "maker": t.get("maker", "Not known"), "ours": t.get("maker") == "Ours",
                "licence": t.get("licence"), "pack_version": None, "version": t.get("version"),
                "touches": t.get("touches", []), **extra}
    return ([item("tools", "tool", t) for t in plain["tools"]]
            + [item("ai", "ai", t) for t in plain["who"]]
            + [item("not-read", "pack", t, read=False) for t in plain["seen_not_read"]])


def build(packs, old=None):
    plain = load(os.path.join(CREW, "plain.json"))
    pins = load(os.path.join(CREW, "outside.json"))["packs"]
    ours_meta = {"maker": "Ours", "licence": "MIT",
                 "version": load(os.path.join(ROOT, ".claude-plugin", "plugin.json"))["version"]}
    entries = scan(OURS, ROOT, plain["ours"], ours_meta)
    read = set()
    for pack, path in packs.items():
        pin = pins[pack]
        entries += scan(pack, path, plain.get(pack, {}), {"maker": pin["maker"], "licence": pin["licence"],
                                                          "version": pin["current"]["ref"]})
        read.add(pack)
    entries += [e for e in (old or {}).get("entries", []) if e["pack"] in pins and e["pack"] not in read]
    entries += fixed(plain)
    return {"who": plain["who"], "entries": sorted(entries, key=lambda e: e["id"])}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack", action="append", default=[], help="name=folder of an outside pack to read")
    ap.add_argument("--check", action="store_true", help="fail if our own entries are out of date")
    a = ap.parse_args(argv)
    old = load(OUT, {"entries": []})
    new = build(dict(p.split("=", 1) for p in a.pack), old)
    if a.check:
        if new != old:
            print("FAIL: crew/register.json is out of date: run python3 scripts/crew/register.py")
            return 1
        print("OK: crew register is up to date")
        return 0
    ids = [e["id"] for e in new["entries"]]
    assert len(ids) == len(set(ids)), "two entries share an id"
    save(OUT, new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
