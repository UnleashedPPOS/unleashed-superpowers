#!/usr/bin/env python3
"""compare list | compare run <eval> --old <side> --new <side> | compare page <old> <new>"""
from __future__ import annotations

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="compare", description="Old against new, before anything changes.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="the evals you can name")
    run = sub.add_parser("run", help="run one eval on both sides")
    run.add_argument("eval")
    run.add_argument("--old", required=True, help="current, model=ID, prompt=FILE, branch=REF (comma-joined)")
    run.add_argument("--new", required=True)
    run.add_argument("--recorded", help="'repo' (the repo's own fake model) or a recordings JSON; no network, no money")
    run.add_argument("--record", help="save live answers to this file for replaying")
    run.add_argument("--repeats", type=int)
    run.add_argument("--cap", type=float, default=1.0, help="stop the run at this many dollars (default 1)")
    run.add_argument("--min-examples", type=int)
    page = sub.add_parser("page", help="compare two versions of a screen at phone and desktop width")
    page.add_argument("old", help="file, URL or repo:ref:path")
    page.add_argument("new")
    for p in (run, page):
        p.add_argument("--repos-dir")
        p.add_argument("--out")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "list":
            for name, spec in sorted(core.load_registry().items()):
                sides = "branch" if spec.get("kind") == "suite" else "model, prompt, branch"
                print(f"{name:24} {sides:22} {spec['about']}")
            return 0
        if args.cmd == "page":
            import screens
            result = screens.compare(args.old, args.new, repos_dir=args.repos_dir, out=args.out)
        else:
            result = core.run(args.eval, args.old, args.new, repos_dir=args.repos_dir, out=args.out,
                              recorded=args.recorded, record=args.record, repeats=args.repeats, cap=args.cap,
                              min_examples=args.min_examples)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, ET.ParseError) as err:
        print(f"compare: {err}", file=sys.stderr)
        return 2
    print(f"{result['headline'].upper()}: {result['why']}")
    for case in result.get("worse", [])[:10]:
        print(f"  worse: {case}{'  (safety)' if case in result['safety_worse'] else ''}")
    if "examples" in result:
        print(f"{result['examples']} examples, old {result['old_score']:.0%} -> new {result['new_score']:.0%}, "
              f"spent ${result['spent_usd']:.4f}{', STOPPED AT CAP' if result['stopped_by_cap'] else ''}")
    print(f"page: {result['out']}/report.html")
    return 1 if result["verdict"] == "worse" else 0


if __name__ == "__main__":
    sys.exit(main())
