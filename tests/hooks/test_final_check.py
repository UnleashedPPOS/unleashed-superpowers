"""The final check: a planted "merged but switched off", a planted cut-off label, and a good case.

The browser cases serve real pages and drive them with skills/final-check/scripts/look.js.
They are skipped only where node or Playwright's browser is missing; the ledger cases always run.
"""
import functools
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "skills", "final-check", "scripts")
LOOK = os.path.join(SCRIPTS, "look.js")
sys.path.insert(0, SCRIPTS)
import finished  # noqa: E402


def have_browser():
    try:
        return subprocess.run(
            ["node", "-e", "require('fs').accessSync(require('playwright').chromium.executablePath())"],
            capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# One app. The Export button ships in the code but only shows when the live flag is on.
APP = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Contacts</title>
<style>body{font:16px/1.4 sans-serif;margin:16px}.row{display:flex;gap:12px}.card{flex:1;border:1px solid #999;padding:12px}
button{min-height:44px;padding:0 16px}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}
.log{height:60px;overflow:auto;border:1px solid #ccc}.menu{height:0;overflow:hidden}%(css)s</style>
<h1>Contacts</h1><a class=sr href=#m>Skip to content</a><div class=menu>A closed menu with long words in it</div>
<div class=row><div class=card>People<br>12</div><div class=card>%(card)s</div></div>
<div class=log>one<br>two<br>three<br>four<br>five<br>six</div>
<p><button id=x hidden>%(label)s</button></p><p id=m role=status></p>
<script>fetch('%(flags)s').then(r=>r.json()).then(f=>{x.hidden=!f.export});
x.onclick=()=>{%(click)s}</script>"""
GOOD = {"css": "", "card": "Firms<br>3", "label": "Export contacts", "flags": "on.json",
        "click": "m.textContent='Working';setTimeout(()=>m.textContent='Export ready',300)"}
PAGES = {
    "good": {},
    "off": {"flags": "off.json"},
    "cut": {"css": "#x{width:90px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}"},
    "spill": {"css": "#x{width:90px;white-space:nowrap}"},
    "split": {"css": "#x{width:75px;padding:0;word-break:break-all}"},
    "uneven": {"css": ".row{align-items:flex-start}", "card": "Firms<br>3<br>two of them are new"},
    "slow": {"click": "setTimeout(()=>m.textContent='Export ready',1800)"},
    "dead": {"click": ""},
    "field": {"card": "Firms<br><select style=width:60px><option>Every other Wednesday</select>"},
    "buttons": {"css": "#x+button{min-height:60px}", "label": "Export contacts</button> <button>Print"},
    "junk": {"card": "Firms<br>undefined"},
}
TAP = ["--tap", "Export contacts", "--then", "Export ready"]


@unittest.skipUnless(have_browser(), "node with a Playwright browser is not installed")
class LiveScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        site = os.path.join(cls.tmp.name, "site")
        os.mkdir(site)
        for name, change in PAGES.items():
            with open(os.path.join(site, f"{name}.html"), "w") as f:
                f.write(APP % {**GOOD, **change})
        for name in ("on", "off"):
            with open(os.path.join(site, f"{name}.json"), "w") as f:
                json.dump({"export": name == "on"}, f)

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        with ThreadPoolExecutor(3) as pool:
            cls.runs = dict(zip(PAGES, pool.map(cls.look, PAGES)))

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    @classmethod
    def out(cls, name):
        return os.path.join(cls.tmp.name, "out", name)

    @classmethod
    def look(cls, name, see="Export contacts", steps=TAP):
        url = f"http://127.0.0.1:{cls.server.server_port}/{name}.html"
        return subprocess.run(["node", LOOK, url, cls.out(name), "--see", see, *steps],
                              capture_output=True, text=True, timeout=110)

    def ledger(self, name, extra=""):
        rows = LEDGER.replace("YES | no screen: export run live, 12 rows back", f"YES | look={self.out(name)}/look.json {extra}")
        return finished.judge(rows)

    def assertFound(self, name, kind, words=""):
        run = self.runs[name]
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        for width in ("phone", "desktop"):
            self.assertIn(f"{width}: {kind}: ", run.stdout)
        self.assertIn(words, run.stdout)

    def test_good_case_passes(self):
        run = self.runs["good"]
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        for picture in ("phone.png", "desktop.png", "phone-after-tap-1.png", "desktop-after-tap-1.png"):
            self.assertTrue(os.path.getsize(os.path.join(self.out("good"), picture)) > 1000)
        self.assertEqual(self.ledger("good"), (0, [], []))

    def test_merged_but_switched_off(self):
        self.assertFound("off", "not there", '"Export contacts" is not on the screen')
        code, problems, _ = self.ledger("off")
        self.assertEqual(code, 1, "every other line says DONE, so only the live look can catch it")
        self.assertIn("not on the screen", problems[0])

    def test_cut_off_label(self):
        self.assertFound("cut", "cut-off words", '"Export contacts" is cut off')
        self.assertEqual(self.ledger("cut")[0], 1)

    def test_other_untidy_screens(self):
        self.assertFound("spill", "cut-off words", "spills out of its box")
        self.assertFound("split", "cut-off words", "is split over two lines")
        self.assertFound("uneven", "uneven boxes")
        self.assertFound("field", "cut-off words", '"Every other Wednesday" is cut off')
        self.assertFound("buttons", "uneven boxes")
        self.assertFound("junk", "broken words", "shows undefined")

    def test_slow_and_dead_buttons(self):
        self.assertFound("slow", "slow button", "no sign of life")
        self.assertFound("dead", "dead button", "does nothing")

    def test_accepting_a_finding_needs_a_reason(self):
        self.assertEqual(self.ledger("uneven", "accepted:")[0], 1)
        self.assertEqual(self.ledger("uneven", "accepted: a timeline, uneven by design")[0], 0)

    def test_refuses_what_it_cannot_prove_or_must_not_do(self):
        already = self.look("good", steps=["--tap", "Export contacts", "--then", "People"])
        self.assertEqual(already.returncode, 2, already.stdout)
        self.assertIn("proves nothing", already.stderr)
        sends = self.look("good", steps=["--tap", "Send invites", "--then", "Sent"])
        self.assertEqual(sends.returncode, 2)
        self.assertIn("test account", sends.stderr)


LEDGER = """## Finished
- reviewed: DONE | second reader on 1a2b3c4, 0 open
- ship-checked: DONE | .claude/ship-check-reports/2026-12-31-export.md
- merged: DONE | 5d6e7f8 is in origin/main
- migrated: N/A | no database change
- deployed: DONE | https://app.example.com/version returns 5d6e7f8
- switched on: DONE | live settings read back export=true
- final check: YES | no screen: export run live, 12 rows back

## Next heading
- merged: NOT DONE
"""


class Ledger(unittest.TestCase):
    def swap(self, step, line):
        rows = [f"- {step}: {line}" if r.startswith(f"- {step}:") else r for r in LEDGER.split("## Next")[0].splitlines()]
        return finished.judge("\n".join(r for r in rows if not r.endswith(": GONE")))

    def refused(self, step, line, why):
        code, problems, _ = self.swap(step, line)
        self.assertEqual(code, 1, line)
        self.assertIn(why, " ".join(problems))

    def test_good_ledger(self):
        self.assertEqual(finished.judge(LEDGER), (0, [], []))

    def test_every_step_is_needed(self):
        for step in finished.STEPS:
            self.refused(step, "GONE", f"{step}: no line")
            self.refused(step, "DONE", "without proof")
            self.refused(step, "NOT DONE | no time", step)
            self.refused(step, "OWNER | founder flips it", step)
        self.refused("final check", "GONE", "not run")
        self.refused("final check", "NOT RUN | no login", "NOT RUN")
        self.refused("final check", "NO | button missing", "button missing")

    def test_merged_is_not_switched_on(self):
        self.refused("switched on", "DONE | export=false in live settings", "says it is off")
        self.refused("switched on", "DONE | flag is off, PR #12", "says it is off")
        self.refused("switched on", "DONE | PR #12 merged to main 5d6e7f8", "not switched on")
        self.refused("switched on", "DONE | merged and deployed https://github.com/a/b/pull/12", "not switched on")

    def test_promises_and_vague_proof(self):
        self.refused("deployed", "DONE | should be live in 5 minutes", "promise")
        self.refused("deployed", "DONE | looks good", "nothing in the proof")

    def test_only_the_four_exceptions_may_wait(self):
        for reason in ("legal", "sending", "spending", "deleting"):
            code, problems, waiting = self.swap("switched on", f"WAITING {reason} | first batch of 40 emails")
            self.assertEqual((code, problems, len(waiting)), (2, [], 1), reason)
        self.refused("switched on", "WAITING login | store account", "waiting is only for")
        self.refused("switched on", "WAITING | later", "waiting is only for")
        self.refused("switched on", "WAITING legal", "say yes to")
        self.refused("reviewed", "WAITING legal | terms", "cannot wait")
        self.refused("ship-checked", "WAITING spending | tokens", "cannot wait")

    def test_na(self):
        self.refused("migrated", "N/A", "needs a reason")
        self.refused("switched on", "N/A | nothing to switch", "cannot be N/A")

    def test_looks_need_real_pictures(self):
        self.refused("final check", "YES | looks great", "look=<look.json>")
        self.refused("final check", "YES | look=/nowhere/look.json", "cannot read")
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "look.json"), "w") as f:
                json.dump({"views": [{"width": w, "found": [], "pictures": [f"{d}/{w}.png"]} for w in ("phone", "desktop")]}, f)
            self.refused("final check", f"YES | look={d}/look.json", "picture is missing")

    def test_command_line(self):
        run = subprocess.run([sys.executable, os.path.join(SCRIPTS, "finished.py"), "-"], input=LEDGER, capture_output=True, text=True)
        self.assertEqual((run.returncode, run.stdout), (0, "FINISHED\n"))


if __name__ == "__main__":
    unittest.main()
