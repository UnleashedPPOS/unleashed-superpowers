"""Lead Gen's reply-intent golden set through its own production classifier."""
import asyncio
import sys

from common import CASES, REPO, ask, main

sys.path[:0] = [str(REPO), str(REPO / "src")]
from evals import reply_intent as ri  # noqa: E402  (the repo's own eval)
from evals.mock_models import MockInboxModel  # noqa: E402

GOLDEN = CASES / "evals" / "golden" / "reply_intent.yaml"


class Model:
    async def chat(self, *, model, messages, **kw):
        reply = ask(messages, model=model, temperature=kw.get("temperature"), max_tokens=kw.get("max_tokens"),
                    json=bool(kw.get("response_format")))
        if reply.get("repo_fake"):
            return await MockInboxModel().chat(model=model, messages=reply["messages"])
        return reply["content"], {}


def cases():
    return [{"id": c.id, "safety": c.label == "unsubscribe"} for c in ri.load_golden(GOLDEN)]


def run(case_id):
    case = next(c for c in ri.load_golden(GOLDEN) if c.id == case_id)
    got = asyncio.run(ri.predict_inbound([case], Model()))[case_id]
    return {"score": float(got == case.label), "answer": got, "question": case.text,
            "detail": "" if got == case.label else f"expected {case.label}"}


main(cases, run)
