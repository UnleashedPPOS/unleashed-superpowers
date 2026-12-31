"""Voice's call-note eval: its own cases and graders, with the model call sent through the gateway."""
import sys
from types import SimpleNamespace

from common import CASES, REPO, ask, main

sys.path[:0] = [str(REPO)]


def cases():
    import json
    rows = (CASES / "eval" / "voice" / "call_gist.jsonl").read_text().splitlines()
    return [{"id": json.loads(r)["id"], "safety": True} for r in rows if r.strip()]


def run(case_id):
    import pytest
    from tests import test_call_gist_eval as ev  # the repo's own graders
    case = next(c for c in ev.CASES if c["id"] == case_id)
    patch = pytest.MonkeyPatch()
    said = []
    original = patch.setattr

    def setattr_(target, name, value, **kw):
        if name != "chat_completion":
            return original(target, name, value, **kw)

        async def chain(messages, **kwargs):
            reply = ask(messages, model=kwargs.get("model"))
            if reply.get("repo_fake"):
                return await value(messages, **kwargs)
            said.append(reply["content"])
            return SimpleNamespace(text=reply["content"])

        return original(target, name, chain, **kw)

    patch.setattr = setattr_
    scope, result = ev.run_case(case, patch)
    marks = ev.grade(case, scope, result)
    patch.undo()
    failed = [k for k, ok in marks.items() if not ok]
    summary = result.summary if result is not None else ""
    return {"score": 0.0 if failed else 1.0, "answer": summary or (said[-1] if said else ""),
            "question": "\n".join(f"{t['role']}: {t['text']}" for t in case["transcript"]),
            "detail": "failed: " + ", ".join(failed) if failed else ""}


main(cases, run)
