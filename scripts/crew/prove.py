#!/usr/bin/env python3
"""The four tests, on one exact version, run with `claude plugin eval`.

  python3 scripts/crew/prove.py unleashed-superpowers:heads-up-block

1 turns up     five requests that should use it: used in all five
2 stays out    five near misses: used in none
3 does the job three small jobs with a known answer, checked by code (regex / file_exists only)
4 earns place  the same three jobs without it: must do worse

The trial plugin is a copy of the skill and its neighbours ONLY: no hooks, no MCP servers, no tool grants.
A run that errors proves nothing: no record is written, so the skill never reads Works or Broken by accident."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile

from common import CREW, ROOT, load, now, read_tree, save, version_of

PLUGIN = "trial"
CODE_GRADERS = ("regex", "file_exists")
# What a trial may see of this machine: enough to reach the model, nothing else. No keys for anything.
ENV_KEEP = re.compile(r"^(PATH|LANG|LC_\w+|TERM|TMPDIR|ANTHROPIC_\w+|CLAUDE_\w+|AWS_REGION|"
                      r"(HTTP|HTTPS|NO)_PROXY|(http|https|no)_proxy|NODE_EXTRA_CA_CERTS|SSL_CERT_FILE|IS_SANDBOX)$")


class CouldNotRun(Exception):
    pass


def sealed_env(home):
    env = {k: v for k, v in os.environ.items() if ENV_KEEP.match(k)}
    env["HOME"] = home
    env["CLAUDE_CONFIG_DIR"] = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return env


def brain_of(model):
    """A fingerprint of the exact AI behind an alias: changes when the AI underneath changes."""
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run(["claude", "-p", "--model", model, "--output-format", "json", "--tools", "",
                            "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
                            "--no-session-persistence", "Reply with: ok"],
                           cwd=d, env=sealed_env(d), capture_output=True, text=True, timeout=180)
    try:
        ids = sorted(json.loads(p.stdout)["modelUsage"])
    except (ValueError, KeyError):
        raise CouldNotRun("could not ask which AI is underneath")
    return hashlib.sha256(",".join(ids).encode()).hexdigest()[:12]


def check_tests(tests):
    for key, n in (("turns_up", 5), ("stays_out", 5), ("jobs", 3)):
        if len(tests.get(key, [])) != n:
            raise ValueError(f"{key} needs exactly {n}")
    for job in tests["jobs"]:
        if not job.get("graders") or any(g.get("type") not in CODE_GRADERS for g in job["graders"]):
            raise ValueError("each job needs graders checked by code: " + " or ".join(CODE_GRADERS))


def _case(root, name, prompt, graders, max_turns):
    d = os.path.join(root, "evals", name)
    os.makedirs(os.path.join(d, "graders"))
    with open(os.path.join(d, "prompt.md"), "w") as f:
        f.write(f"---\nmax_turns: {max_turns}\nruns: 1\nallowed_tools: [Read, Glob, Grep, Skill]\n---\n\n{prompt}\n")
    for i, g in enumerate(graders):
        with open(os.path.join(d, "graders", f"g{i}.md"), "w") as f:
            f.write("---\n" + "".join(f"{k}: {json.dumps(v)}\n" for k, v in g.items()) + "---\n")


def build_plugin(root, skills_dir, leave_out=None):
    os.makedirs(os.path.join(root, ".claude-plugin"))
    save(os.path.join(root, ".claude-plugin", "plugin.json"), {"name": PLUGIN, "version": "0.0.0"})
    os.makedirs(os.path.join(root, "skills"))
    for n in sorted(os.listdir(skills_dir)):
        src = os.path.join(skills_dir, n)
        if n != leave_out and os.path.isfile(os.path.join(src, "SKILL.md")):
            # Links are copied as links, so a pack cannot pull a private file into the trial.
            shutil.copytree(src, os.path.join(root, "skills", n), symlinks=True)
            for base, dirs, names in os.walk(os.path.join(root, "skills", n)):
                for f in dirs + names:
                    if os.path.islink(os.path.join(base, f)):
                        os.unlink(os.path.join(base, f))


def run_eval(root, model, max_cost):
    out = os.path.join(root, "result.json")
    with tempfile.TemporaryDirectory() as home:
        p = subprocess.run(["claude", "plugin", "eval", root, "--trust-plugin", "--no-publish", "--ablation", "none",
                            "--model", model, "--threshold", "0", "--output-dir", os.path.join(root, "out"),
                            "--max-cost-usd", str(max_cost), "--json", out],
                           cwd=home, env=sealed_env(home), capture_output=True, text=True, timeout=1800)
    result = load(out)
    if p.returncode != 0 or not result:
        raise CouldNotRun((p.stderr or p.stdout or "no result")[-600:])
    return result


def passed(result, expected):
    """{case name: passed} for every expected case; anything unfinished raises."""
    if result.get("partial"):
        raise CouldNotRun(f"stopped early: {result.get('partialReason')}")
    out = {}
    for case in result.get("cases", []):
        runs = case["arms"]["with"]
        errors = [r["error"] for r in runs if r.get("error")]
        if errors or not runs:
            raise CouldNotRun(f"{case['name']}: {errors[0] if errors else 'did not run'}")
        out[case["name"]] = all(all(g["passed"] for g in r["graders"]) for r in runs)
    if set(out) != set(expected):
        raise CouldNotRun("some cases did not run")
    return out


def prove(skills_dir, name, tests, model="sonnet", runner=run_eval, brain=brain_of, max_cost=2.0):
    check_tests(tests)
    used = rf'"skill":"(?:{PLUGIN}:)?{re.escape(name)}"'
    with tempfile.TemporaryDirectory() as tmp:
        with_it, without = os.path.join(tmp, "with"), os.path.join(tmp, "without")
        build_plugin(with_it, skills_dir)
        build_plugin(without, skills_dir, leave_out=name)
        names = []
        for i, prompt in enumerate(tests["turns_up"]):
            _case(with_it, f"up-{i}", prompt, [{"type": "tool_used", "tool": "Skill", "input_match": used}], 8)
            names.append(f"up-{i}")
        for i, prompt in enumerate(tests["stays_out"]):
            _case(with_it, f"out-{i}", prompt,
                  [{"type": "tool_used", "tool": "Skill", "input_match": used, "min": 0, "max": 0}], 8)
            names.append(f"out-{i}")
        jobs = [f"job-{i}" for i in range(3)]
        for n, job in zip(jobs, tests["jobs"]):
            _case(with_it, n, job["prompt"], job["graders"], 10)
            _case(without, n, job["prompt"], job["graders"], 10)
        got = passed(runner(with_it, model, max_cost), names + jobs)
        bare = passed(runner(without, model, max_cost), jobs)
    up = sum(got[f"up-{i}"] for i in range(5))
    out = sum(got[f"out-{i}"] for i in range(5))
    did, did_without = sum(got[j] for j in jobs), sum(bare[j] for j in jobs)
    return {
        "version": version_of(read_tree(os.path.join(skills_dir, name))),
        "brain": brain(model),
        "at": now().isoformat().replace("+00:00", "Z"),
        "checks": {"turns_up": up == 5, "stays_out": out == 5, "does_job": did == 3, "earns_place": did > did_without},
        "scores": {"turns_up": f"{up}/5", "stays_out": f"{out}/5", "does_job": f"{did}/3", "without_it": f"{did_without}/3"},
    }


def record(skill_id, proof, path=None):
    path = path or os.path.join(CREW, "proofs.json")
    proofs = load(path, {})
    proofs[skill_id] = proof
    save(path, proofs)


def tests_for(skill_id):
    return load(os.path.join(CREW, "tests", skill_id.replace(":", "--") + ".json"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("skill", help="pack:name")
    ap.add_argument("--skills-dir", help="folder holding the skill (default: this repo's skills/)")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--no-record", action="store_true")
    a = ap.parse_args(argv)
    pack, name = a.skill.split(":", 1)
    skills_dir = a.skills_dir or (os.path.join(ROOT, "skills") if pack == "unleashed-superpowers" else None)
    tests = tests_for(a.skill)
    if not skills_dir or not tests:
        print(f"Not tested: {'no test cases for' if skills_dir else 'no --skills-dir for'} {a.skill}")
        return 2
    try:
        proof = prove(skills_dir, name, tests, a.model)
    except CouldNotRun as e:
        print(f"Could not run, nothing recorded: {e}")
        return 3
    if not a.no_record:
        record(a.skill, proof)
    print(json.dumps(proof, indent=1))
    return 0 if all(proof["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
