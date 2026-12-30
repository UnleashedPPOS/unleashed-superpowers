"""One self-contained results page, in plain words."""
from __future__ import annotations

from html import escape

CSS = """body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:0 auto;padding:16px;color:#111;background:#fff}
.verdict{padding:20px;border-radius:12px;color:#fff}.verdict h1{margin:0}.worse{background:#b3261e}.better{background:#1b6e3c}
.same{background:#44546a}.too_few{background:#8a5a00}.changed{background:#1d4f91}
.pair{display:flex;gap:12px;flex-wrap:wrap}.pair>div{flex:1;min-width:280px}pre{white-space:pre-wrap;word-break:break-word;background:#f3f4f6;padding:10px;border-radius:8px}
.ex{border:1px solid #ddd;border-radius:10px;padding:12px;margin:12px 0}.tag{background:#b3261e;color:#fff;border-radius:6px;padding:1px 8px;font-size:13px}
table{border-collapse:collapse}td,th{border:1px solid #ddd;padding:6px 12px;text-align:left}img{max-width:100%;border:1px solid #ccc}
@media(prefers-color-scheme:dark){body{background:#111;color:#eee}pre{background:#222}.ex,td,th{border-color:#444}}"""


def page(title: str, body: str) -> str:
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{escape(title)}</title><style>{CSS}</style></head><body>{body}</body></html>")


def banner(result: dict) -> str:
    return f"<div class='verdict {result['verdict']}'><h1>{escape(result['headline'])}</h1><p>{escape(result['why'])}</p></div>"


def _example(pair: dict, answers: list) -> str:
    rows = [a for a in answers if a["case"] == pair["id"]]
    question = next((a.get("question") for a in rows if a.get("question")), "")
    cols = ""
    for side, label in (("old", "Old"), ("new", "New")):
        mine = [a for a in rows if a["side"] == side]
        shown = "".join(
            f"<pre>{escape(str(a['answer'])[:4000] or '(no answer)')}</pre>"
            + (f"<small>{escape(a['detail'])}</small>" if a.get("detail") else "") for a in mine)
        cols += f"<div><b>{label}: {pair[side]:.0%}</b>{shown}</div>"
    tag = " <span class='tag'>safety or privacy</span>" if pair["safety"] else ""
    asked = f"<pre>{escape(question[:2000])}</pre>" if question else ""
    return f"<div class='ex'><h3>{escape(pair['id'])}{tag}</h3>{asked}<div class='pair'>{cols}</div></div>"


def render(result: dict, pairs: list, answers: list) -> str:
    by_id = {p["id"]: p for p in pairs}
    body = banner(result)
    if result["answers_from"] in ("recorded answers", "the repo's own fake model"):
        body += "<p><b>Practice run:</b> these answers are recorded or fake. They show the tool works, not how good any model is.</p>"
    body += "".join(f"<p><b>Note:</b> {escape(n)}</p>" for n in result.get("notes", []))
    seconds = {s: sum(a["seconds"] for a in answers if a["side"] == s) for s in ("old", "new")}
    cost = {s: sum(a["usd"] for a in answers if a["side"] == s) for s in ("old", "new")}
    body += (f"<table><tr><th></th><th>Old</th><th>New</th></tr>"
             f"<tr><td>What was run</td><td>{escape(result['old'])}</td><td>{escape(result['new'])}</td></tr>"
             f"<tr><td>Average score</td><td>{result['old_score']:.0%}</td><td>{result['new_score']:.0%}</td></tr>"
             f"<tr><td>Cost (estimate)</td><td>${cost['old']:.4f}</td><td>${cost['new']:.4f}</td></tr>"
             f"<tr><td>Time</td><td>{seconds['old']:.1f}s</td><td>{seconds['new']:.1f}s</td></tr></table>"
             f"<p>Test: <b>{escape(result['eval'])}</b>. {result['examples']} examples, {result['repeats']} go(es) each. "
             f"Spent ${result['spent_usd']:.4f} of a ${result['cap_usd']:.2f} limit.</p>")
    for title, ids in (("Got worse", result["worse"]), ("Got better", result["better"])):
        body += f"<h2>{title} ({len(ids)})</h2>" + ("".join(_example(by_id[i], answers) for i in ids) or "<p>None.</p>")
    if result["unscored"]:
        body += f"<h2>Could not be scored ({len(result['unscored'])})</h2>" + "".join(
            f"<p>{escape(i)}: {escape(next((a['detail'] for a in answers if a['case'] == i and a['score'] is None), 'not run'))}</p>"
            for i in result["unscored"])
    rest = [p for p in pairs if p["id"] not in result["worse"] and p["id"] not in result["better"]]
    body += f"<details><summary>Unchanged ({len(rest)})</summary>{''.join(_example(p, answers) for p in rest)}</details>"
    return page(f"{result['headline']}: {result['eval']}", body)
