import json
import os
import sys

sys.path.insert(0, os.environ["TOY_ADAPTERS"] if "TOY_ADAPTERS" in os.environ else sys.argv[1])
from common import CASES, ask  # noqa: E402

cmd = sys.argv[2]
rows = json.loads((CASES / "cases.json").read_text())
if cmd == "list":
    out = [{"id": r["id"], "safety": r["safety"]} for r in rows]
else:
    reply = ask([{"role": "user", "content": sys.argv[3]}])["content"]
    out = {"score": float(reply == "yes"), "answer": reply}
print("COMPARE:" + json.dumps(out))
