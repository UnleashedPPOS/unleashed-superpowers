"""scripts/stats.py on made-up session records."""
import json, os, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import stats  # noqa: E402

START = datetime.now(timezone.utc) - timedelta(days=1)


def at(sec):
    return (START + timedelta(seconds=sec)).isoformat().replace("+00:00", "Z")


def user(sec, text, **extra):
    return {"type": "user", "uuid": f"u{sec}{text}", "timestamp": at(sec), "message": {"content": text}, **extra}


def reply(sec, mid, out=1_000_000, model="claude-sonnet-5-6"):
    return {"type": "assistant", "timestamp": at(sec), "message": {"id": mid, "model": model, "usage": {"output_tokens": out}}}


class Stats(unittest.TestCase):
    def collect(self, files):
        with tempfile.TemporaryDirectory() as d:
            for name, rows in files.items():
                p = os.path.join(d, name)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w") as f:
                    f.write("not json\n" + "".join(json.dumps(r) + "\n" for r in rows))
            return stats.summarise(*stats.collect(d))

    def test_right_first_time_time_and_cost(self):
        s = self.collect({"p/a.jsonl": [
            user(0, "add a button"), reply(60, "m1"), reply(61, "m1"),
            user(100, "No, that's wrong"), reply(130, "m2"),
            user(200, "thanks, now the docs"), reply(2000, "m3"),
        ]})
        self.assertEqual((s["requests"], s["right_first_time"], s["no_follow_up"]), (3, 2, 1))
        self.assertEqual(s["dollars"], 30.0)  # m1 once, m2, m3 at $10 per million output
        self.assertEqual(s["minutes_total"], round((61 + 30 + 300) / 60, 1))  # idle gap capped

    def test_interrupt_counts_and_non_prompts_dont(self):
        s = self.collect({"p/a.jsonl": [
            user(0, "go"), user(5, "[Request interrupted by user]"),
            user(10, "<task-notification>x", origin={"kind": "task-notification"}),
            user(11, [{"type": "tool_result", "content": "no, wrong"}]),
            user(12, "hidden", isMeta=True),
        ]})
        self.assertEqual((s["requests"], s["right_first_time"]), (1, 0))

    def test_scheduled_run_is_a_request(self):
        s = self.collect({"p/a.jsonl": [user(0, "nightly job", origin={"kind": "task-notification", "subkind": "scheduled-trigger"})]})
        self.assertEqual(s["requests"], 1)

    def test_sub_agent_cost_counts_but_not_its_prompt(self):
        s = self.collect({"p/a.jsonl": [user(0, "go"), reply(1, "m1")],
                          "p/a/subagents/x.jsonl": [user(2, "brief"), reply(3, "m2")]})
        self.assertEqual((s["requests"], s["dollars"]), (1, 20.0))

    def test_unknown_model_is_reported_not_guessed(self):
        s = self.collect({"p/a.jsonl": [user(0, "go"), reply(1, "m1", model="mystery-1")]})
        self.assertEqual((s["dollars"], s["unpriced"]), (0.0, ["mystery-1"]))
        self.assertIn("mystery-1", stats.report(s, 30))

    def test_cache_prices(self):
        u = {"input_tokens": 0, "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 2_000_000,
             "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000}}
        self.assertAlmostEqual(stats.cost("claude-opus-5-6[1m]", u), .20 + 5 + 8)

    def test_ordinary_follow_ups_are_not_corrections(self):
        for text in ("no problem, carry on", "great, again for the other page", "add a stop button"):
            self.assertIsNone(stats.CORRECTION.search(text), text)

    def test_empty_report_and_no_message_text(self):
        self.assertIn("No session records", stats.report(self.collect({}), 7))
        s = self.collect({"p/a.jsonl": [user(0, "secret project name"), reply(1, "m1")]})
        self.assertNotIn("secret project", stats.report(s, 30))


if __name__ == "__main__":
    unittest.main()
