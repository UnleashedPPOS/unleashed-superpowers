"""The whole adapter contract: `list` prints the examples, `run <id>` prints one score. Standard library only."""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(os.environ.get("COMPARE_REPO", "."))
CASES = Path(os.environ.get("COMPARE_CASES", "."))


def ask(messages, role="answer", **extra) -> dict:
    """{'content': ...} from the gateway, or {'repo_fake': True, 'messages': ...}."""
    body = json.dumps({"role": role, "messages": messages, **extra}).encode()
    req = urllib.request.Request(os.environ["COMPARE_GATEWAY"], data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=600) as res:
            return json.load(res)
    except urllib.error.HTTPError as err:
        raise RuntimeError(json.load(err).get("error", "gateway refused")) from None


def main(list_cases, run_case):
    out = list_cases() if sys.argv[1] == "list" else run_case(sys.argv[2])
    print("COMPARE:" + json.dumps(out), flush=True)
