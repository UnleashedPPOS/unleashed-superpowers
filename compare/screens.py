"""Old beside new at phone and desktop width, with what changed marked."""
from __future__ import annotations

import base64
import difflib
import json
import os
import re
import subprocess
import tempfile
import time
from html import escape
from pathlib import Path

import core
import report
import verdict as vd

# Wording a page must not lose. Counted per phrase, so a data row that merely mentions "privacy" does not count.
SAFETY_PHRASES = [re.compile(p, re.I) for p in (
    r"privacy (policy|notice)", r"\bterms\b", r"\bconsent\b", r"unsubscribe", r"\bopt[ -]?out\b", r"delete (my |your )?(account|data)",
    r"cancel (any ?time|subscription|my plan)", r"\bcrisis\b", r"samaritans", r"\bemergency\b")]


def lost_wording(old_lines: list[str], new_lines: list[str]) -> list[str]:
    """Old lines carrying a safety phrase that the new page no longer says anywhere."""
    new_text = "\n".join(new_lines)
    lost = []
    for phrase in SAFETY_PHRASES:
        if not phrase.search(new_text):
            lost += [ln for ln in old_lines if "\t" not in ln and phrase.search(ln)][:1]  # table rows are data
    return lost


def locate(spec: str, repos_dir: Path, temp: Path, name: str) -> str:
    if spec.startswith(("http://", "https://", "file://")):
        return spec
    if Path(spec).is_file():
        return Path(spec).resolve().as_uri()
    parts = spec.split(":", 2)
    if len(parts) == 3 and (repos_dir / parts[0]).is_dir():
        root = core.checkout(repos_dir / parts[0], parts[1], temp / name)
        target = (root / parts[2]).resolve()
        if target.is_file() and target.is_relative_to(root.resolve()):
            return target.as_uri()
    raise ValueError(f"no page at '{spec}': give a file, a URL or repo:ref:path")


def judge(views: list[dict]) -> tuple[str, str, list[str]]:
    """Screenshots cannot say 'better'. They can say broken, identical, or changed."""
    problems = []
    for v in views:
        old, new, name = v["old"], v["new"], v["name"]
        if new["errors"] and len(new["errors"]) > len(old["errors"]):
            problems.append(f"{name}: new page errors: {new['errors'][0][:200]}")
        if new["overflow"] and not old["overflow"]:
            problems.append(f"{name}: the new page scrolls sideways")
        gone = lost_wording(old["text"], new["text"])
        if gone:
            problems.append(f"{name}: safety or privacy wording is gone: {gone[0][:200]}")
    if problems:
        return "worse", f"{len(problems)} problem(s) that were not there before.", problems
    if all(v["changed_pct"] == 0 and not v["removed"] and not v["added"] for v in views):
        return "same", "The two versions look identical at both widths.", []
    return "changed", "Nothing broke. The marked areas changed; only you can say if they are better.", []


def compare(old: str, new: str, *, repos_dir=None, out=None) -> dict:
    repos_dir = Path(repos_dir or os.environ.get("COMPARE_REPOS") or core.ROOT.parent)
    out = Path(out or core.ROOT / "compare-runs" / f"{time.strftime('%Y%m%d-%H%M%S')}-page")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp).resolve()
        urls = [locate(s, repos_dir, temp, n) for s, n in ((old, "old"), (new, "new"))]
        done = subprocess.run(["node", str(core.HERE / "shoot.js"), *urls, str(out)], capture_output=True, text=True,
                              timeout=300, env=core.clean_env({k: os.environ[k] for k in ("PLAYWRIGHT_BROWSERS_PATH",) if k in os.environ}))
    if done.returncode:
        raise RuntimeError("screenshots failed: " + " | ".join(done.stderr.strip().splitlines()[-4:]))
    views = json.loads((out / "views.json").read_text())
    for v in views:
        diff = list(difflib.ndiff(v["old"]["text"], v["new"]["text"]))
        v["removed"] = [d[2:] for d in diff if d.startswith("- ")]
        v["added"] = [d[2:] for d in diff if d.startswith("+ ")]
    code, why, problems = judge(views)
    result = {"schema": 1, "kind": "page", "old": old, "new": new, "verdict": code, "headline": vd.WORDS[code], "why": why,
              "problems": problems, "views": [{"name": v["name"], "changed_pct": v["changed_pct"]} for v in views],
              "out": str(out)}
    (out / "results.json").write_text(json.dumps(result, indent=1))

    def img(name):
        return f"<img alt='{name}' src='data:image/png;base64,{base64.b64encode((out / name).read_bytes()).decode()}'>"

    body = report.banner(result) + "".join(f"<p>{escape(p)}</p>" for p in problems)
    body += f"<p>Old: <b>{escape(old)}</b><br>New: <b>{escape(new)}</b></p>"
    for v in views:
        n = v["name"]
        body += (f"<h2>{n} ({v['width']}px): {v['changed_pct']}% changed</h2><div class='pair'>"
                 f"<div><h3>Old</h3>{img(n + '-old.png')}</div><div><h3>New, changes in red</h3>{img(n + '-marked.png')}</div></div>")
        for title, lines in (("Words removed", v["removed"]), ("Words added", v["added"])):
            if lines:
                body += f"<h3>{title}</h3><pre>{escape(chr(10).join(lines[:60]))}</pre>"
    (out / "report.html").write_text(report.page(f"{result['headline']}: page", body))
    return result
