"""Runs one eval on an old and a new side and stores every answer, score, cost and time."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import gateway as gw
import verdict as vd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LINKED = ("node_modules", ".venv")


def load_registry(path=None) -> dict:
    return json.loads(Path(path or HERE / "evals.json").read_text())


def parse_side(text: str) -> dict:
    """'current', or any of model=ID, prompt=FILE, branch=REF joined by commas."""
    side = {"label": text, "model": None, "prompt": None, "branch": None}
    if text != "current":
        for part in text.split(","):
            key, _, value = part.partition("=")
            if key not in ("model", "prompt", "branch") or not value:
                raise ValueError(f"bad side '{text}': use current, model=ID, prompt=FILE or branch=REF")
            side[key] = value
    if side["model"]:
        gw.parse_model(side["model"])
    if side["prompt"]:
        side["prompt_text"] = Path(side["prompt"]).read_text()
    return side


def git(repo, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def checkout(repo: Path, ref: str, into: Path) -> Path:
    """A throwaway clone at ref. The compared repo itself is never touched."""
    for candidate in (ref, f"origin/{ref}"):
        try:
            sha = git(repo, "rev-parse", "--verify", f"{candidate}^{{commit}}")
            break
        except subprocess.CalledProcessError:
            sha = None
    if not sha:
        raise ValueError(f"{repo.name} has no branch or commit '{ref}' (run git fetch first)")
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(into)], check=True)
    git(into, "checkout", "-q", "--detach", sha)
    for name in LINKED:  # dependencies come from the main checkout
        if (repo / name).exists() and not (into / name).exists():
            (into / name).symlink_to(repo / name)
    return into


def clean_env(extra: dict) -> dict:
    """What the compared repo's code sees: no keys, tokens or database addresses."""
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "NODE_PATH", "UV_CACHE_DIR")
    return {**{k: os.environ[k] for k in keep if k in os.environ}, "CI": "1", **extra}


def python_for(repo: Path) -> str:
    venv = repo / ".venv" / "bin" / "python"
    return str(venv) if venv.exists() else "python3"


def command(spec: dict, repo: Path) -> list[str]:
    return [a.replace("{here}", str(HERE)).replace("{python}", python_for(repo)).replace("{repo}", str(repo))
            for a in spec["command"]]


def adapter(spec, code: Path, cases: Path, url: str, *args) -> object:
    env = clean_env({"COMPARE_REPO": str(code), "COMPARE_CASES": str(cases), "COMPARE_GATEWAY": url,
                     "PYTHONDONTWRITEBYTECODE": "1"})
    run = subprocess.run(command(spec, code) + list(args), cwd=code, env=env, capture_output=True, text=True, timeout=600)
    lines = [ln for ln in run.stdout.splitlines() if ln.startswith("COMPARE:")]
    if run.returncode or not lines:
        tail = (run.stderr or run.stdout).strip().splitlines()[-6:]
        raise RuntimeError("adapter failed: " + " | ".join(tail))
    return json.loads(lines[-1][len("COMPARE:"):])


def run_cases(spec, sides, dirs, gateway, url, repeats, answers) -> tuple[list, list, list]:
    cases = adapter(spec, dirs["old"], dirs["old"], url, "list")
    cases.sort(key=lambda c: not c["safety"])  # safety first, so a cap stop still covers it
    pairs, unscored = [], []
    for case in cases:
        scores = {"old": [], "new": []}
        errors = {"old": False, "new": False}
        for repeat in range(repeats):
            for name in ("old", "new"):  # interleaved, so a stop leaves whole pairs
                if gateway.stopped:
                    break
                side = sides[name]
                gateway.begin(name, case["id"], repeat, side["model"], side.get("prompt_text"))
                start = time.monotonic()
                row = {"side": name, "case": case["id"], "repeat": repeat}
                try:
                    out = adapter(spec, dirs[name], dirs["old"], url, "run", case["id"])
                    row.update(answer=out.get("answer", ""), score=float(out["score"]), detail=out.get("detail", ""),
                               question=out.get("question", ""))
                except Exception as err:
                    row.update(answer="", score=None, detail=str(err)[:600])
                if gateway.stopped:
                    row.update(score=None, detail="stopped: spend cap reached")
                elif gateway.failed:
                    row.update(score=None, detail=row.get("detail") or "no model answer")
                elif row["score"] is None:
                    errors[name] = True  # the side's own code broke
                row.update(calls=gateway.calls, usd=round(sum(c["usd"] for c in gateway.calls), 6),
                           seconds=round(time.monotonic() - start, 3))
                answers.append(row)
                if row["score"] is not None:
                    scores[name].append(row["score"])
        if errors["new"] and not errors["old"] and scores["old"]:
            scores["new"] = [0.0] * len(scores["old"])  # only the new code crashes: that is worse
        if scores["old"] and len(scores["new"]) == len(scores["old"]):
            pairs.append({"id": case["id"], "safety": case["safety"],
                          "old": sum(scores["old"]) / len(scores["old"]), "new": sum(scores["new"]) / len(scores["new"])})
        else:
            unscored.append({"id": case["id"], "safety": case["safety"]})
    return cases, pairs, unscored


def junit_results(path: Path) -> dict:
    """JUnit XML (vitest, pytest) or jest's JSON."""
    out = {}
    if path.read_text().lstrip().startswith("{"):
        for suite in json.loads(path.read_text())["testResults"]:
            for t in suite["assertionResults"]:
                if t["status"] in ("passed", "failed"):
                    key = f"{Path(suite['name']).name} :: {t['fullName']}"
                    out[key] = {"score": float(t["status"] == "passed"), "detail": "".join(t["failureMessages"])[:600]}
        return out
    for node in ET.parse(path).getroot().iter("testcase"):
        if node.find("skipped") is not None:
            continue
        bad = node.find("failure")
        if bad is None:
            bad = node.find("error")
        key = f"{node.get('classname', '')} :: {node.get('name', '')}"
        out[key] = {"score": 0.0 if bad is not None else 1.0,
                    "detail": "" if bad is None else (bad.get("message") or "")[:600]}
    return out


def run_suite(spec, sides, dirs, temp: Path, repeats, answers, safety_re) -> tuple[list, list, list]:
    """The repo's own tests, unchanged. Both sides run the OLD side's copy of the tests."""
    if dirs["new"] != dirs["old"] and str(dirs["new"]).startswith(str(temp)):
        for rel in spec["tests"]:
            source, target = dirs["old"] / rel, dirs["new"] / rel
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            if source.is_dir():
                shutil.copytree(source, target)
            elif source.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    results = {}
    for name in ("old", "new"):
        runs = []
        for repeat in range(repeats):
            report = temp / f"{name}-{repeat}.xml"
            cmd = command(spec, dirs[name]) + [a.replace("{out}", str(report)) for a in spec["report_args"]]
            start = time.monotonic()
            done = subprocess.run(cmd, cwd=dirs[name], env=clean_env({}), capture_output=True, text=True, timeout=1800)
            seconds = time.monotonic() - start
            found = junit_results(report) if report.exists() else {}
            if not found:
                if name == "old":
                    raise RuntimeError("the old side's tests did not run: " +
                                       " | ".join((done.stdout + done.stderr).strip().splitlines()[-6:]))
            runs.append(found)
            for case, result in found.items():
                answers.append({"side": name, "case": case, "repeat": repeat, "question": case,
                                "answer": "passed" if result["score"] else "failed", "score": result["score"],
                                "detail": result["detail"], "calls": [], "usd": 0.0,
                                "seconds": round(seconds / len(found), 3)})
        results[name] = runs
    ids = sorted(set().union(*results["old"]))
    cases, pairs = [], []
    for case in ids:
        safety = bool(safety_re.search(case))
        old = [r[case]["score"] for r in results["old"] if case in r]
        new = [r[case]["score"] if case in r else 0.0 for r in results["new"]]  # a lost test counts as failed
        cases.append({"id": case, "safety": safety})
        pairs.append({"id": case, "safety": safety, "old": sum(old) / len(old), "new": sum(new) / len(new)})
    return cases, pairs, []


def run(name, old, new, *, registry=None, repos_dir=None, out=None, recorded=None, record=None, repeats=None,
        cap=gw.DEFAULT_CAP_USD, min_examples=None, env=None, transport=None) -> dict:
    registry = registry or load_registry()
    if name not in registry:
        raise ValueError(f"unknown eval '{name}'. Known: {', '.join(sorted(registry))}")
    spec = registry[name]
    repos_dir = Path(repos_dir or os.environ.get("COMPARE_REPOS") or ROOT.parent)
    repo = Path(spec["repo_path"]) if "repo_path" in spec else repos_dir / spec["repo"]
    if not repo.is_dir():
        raise ValueError(f"repo not found: {repo} (use --repos-dir)")
    sides = {"old": parse_side(old), "new": parse_side(new)}
    suite = spec.get("kind") == "suite"
    if suite and any(s["model"] or s["prompt"] for s in sides.values()):
        raise ValueError(f"'{name}' runs the repo's own offline tests, so only branch= sides make sense")
    if recorded not in (None, "repo"):
        recorded = json.loads(Path(recorded).read_text())
    if recorded == "repo" and any(s["model"] or s["prompt"] for s in sides.values()):
        raise ValueError("the repo's own fake model ignores model= and prompt=; run live or give a recordings file")
    repeats = repeats or (1 if suite or recorded is not None else 3)
    out = Path(out or ROOT / "compare-runs" / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}")
    out.mkdir(parents=True, exist_ok=True)
    extra = {"transport": transport} if transport else {}
    gateway = gw.Gateway(cap, recorded, spec.get("sensitive", True), env, **extra)
    answers: list = []
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp).resolve()
        dirs = {n: checkout(repo, s["branch"], temp / n) if s["branch"] else repo.resolve() for n, s in sides.items()}
        if suite:
            safety_re = re.compile(spec.get("safety", r"safety|privacy|consent|legal"), re.I)
            cases, pairs, unscored = run_suite(spec, sides, dirs, temp, repeats, answers, safety_re)
        else:
            url = gateway.start()
            try:
                cases, pairs, unscored = run_cases(spec, sides, dirs, gateway, url, repeats, answers)
            finally:
                gateway.stop()
    result = vd.decide(pairs, unscored=unscored, stopped=gateway.stopped,
                       min_examples=min_examples or vd.MIN_EXAMPLES)
    result.update(schema=1, eval=name, old=old, new=new, repeats=repeats, unscored=[u["id"] for u in unscored],
                  answers_from="live models" if recorded is None and not suite else
                  "the repo's own tests" if suite else "the repo's own fake model" if recorded == "repo" else "recorded answers",
                  spent_usd=round(gateway.spent, 6), cap_usd=float(cap), stopped_by_cap=gateway.stopped,
                  seconds=round(time.monotonic() - start, 1), out=str(out))
    (out / "results.json").write_text(json.dumps(result, indent=1))
    (out / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers))
    if record:
        Path(record).write_text(json.dumps(gateway.recording, indent=1))
    import report
    (out / "report.html").write_text(report.render(result, pairs, answers))
    return result
