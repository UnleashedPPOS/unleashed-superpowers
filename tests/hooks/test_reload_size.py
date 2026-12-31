"""What every chat loads again after a compaction stays small (founder 2026-12-29).

Measured on 14 chats, 355 compactions: the High-Level text was loaded twice (~4k tokens) and the
ship-check command's full body came back every time (~11k tokens).
"""
import os, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "hooks", "high-level-session-start.sh")


class ReloadSize(unittest.TestCase):
    def start(self, settings=None, flag=True, project=None):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".claude"))
            if flag:
                open(os.path.join(home, ".claude", "high-level-mode"), "w").close()
            if settings:
                with open(os.path.join(home, ".claude", "settings.json"), "w") as f:
                    f.write(settings)
            repo = os.path.join(home, "repo", ".claude")
            os.makedirs(repo)
            if project:
                with open(os.path.join(repo, "settings.json"), "w") as f:
                    f.write(project)
            env = {k: v for k, v in os.environ.items() if k not in ("HIGH_LEVEL_MODE", "CLAUDE_PLUGIN_ROOT")}
            return subprocess.run(["bash", HOOK], capture_output=True, text=True, env={**env, "HOME": home, "CLAUDE_PROJECT_DIR": os.path.dirname(repo)}, timeout=10).stdout

    def test_style_already_loaded_is_not_printed_again(self):
        for name in ("High-Level", "unleashed-superpowers:High-Level"):
            out = self.start('{\n  "outputStyle": "%s",\n "x": 1}' % name)
            self.assertIn("High-Level mode is ON", out)
            self.assertLess(len(out), 300)

    def test_full_rules_when_the_style_is_not_set(self):
        for settings in (None, '{"outputStyle": "Explanatory"}'):
            out = self.start(settings)
            self.assertIn("## While working", out)

    def test_full_rules_when_the_project_sets_another_style(self):
        self.assertIn("## While working", self.start('{"outputStyle": "High-Level"}', project='{"outputStyle": "Explanatory"}'))

    def test_project_with_the_same_style_still_gets_one_line(self):
        out = self.start('{"outputStyle": "High-Level"}', project='{"outputStyle": "unleashed-superpowers:High-Level"}')
        self.assertLess(len(out), 300)

    def test_off_stays_off(self):
        self.assertEqual(self.start('{"outputStyle": "High-Level"}', flag=False), "")

    def test_ship_check_command_is_thin_and_points_at_the_gate(self):
        with open(os.path.join(ROOT, "commands", "ship-check.md")) as f:
            cmd = f.read()
        self.assertLess(len(cmd), 2500)
        gate = "skills/definition-of-done/ship-check.md"
        self.assertIn(gate, cmd)
        with open(os.path.join(ROOT, gate)) as f:
            text = f.read()
        for stage in ("# Stage 1", "# Stage 2", "# Stage 3", "# Stage 4", "# Stage 5", "## Hard Rules"):
            self.assertIn("\n" + stage, text)
        with open(os.path.join(ROOT, "cloud-kit", "MANIFEST")) as f:
            self.assertIn(gate, f.read())  # cloud chats get the gate file too


if __name__ == "__main__":
    unittest.main()
