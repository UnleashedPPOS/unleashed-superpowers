"""Limits that the 2026-12 trim must leave in the always-loaded text, not only in an on-demand skill."""
import os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEPT = {
    "cloud-kit/rules/token-discipline.md": [
        "nothing changed -> end the turn silently",
        "or the agent says it's unsure",
        "Never raise by habit",
        "at most ONE local sub-agent at a time",
    ],
    "cloud-kit/rules/user-handoffs.md": ["never a homepage", "variable names + format"],
    "output-styles/high-level.md": ["With no page, answers go in chat"],
}


class TrimKept(unittest.TestCase):
    def test_limits_stay_always_loaded(self):
        for rel, phrases in KEPT.items():
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                text = f.read()
            for phrase in phrases:
                with self.subTest(file=rel, phrase=phrase):
                    self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
