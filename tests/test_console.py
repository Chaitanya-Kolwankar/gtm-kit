"""The dashboard (console.html): both modes, Feedback view gating, offline, safe JSON embedding."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gtm_kit import load_config, run_batch
from gtm_kit.core import db
from gtm_kit.core import http as web
from gtm_kit.core.config import ConfigError, project_root
from gtm_kit.feedback import outcomes, signal_report
from gtm_kit.pipeline import refresh_console
from tests.test_e2e_mock import FIX, fake_fetch

REPO = Path(__file__).resolve().parents[1]
DATA_RE = re.compile(r'<script id="data" type="application/json">(.*?)</script>', re.S)


def content(page: str) -> str:
    """The page without its <style> and code <script>: what a viewer can be shown (HTML plus embedded data)."""
    page = re.sub(r"<style>.*?</style>", "", page, flags=re.S)
    return re.sub(r"<script>.*?</script>", "", page, flags=re.S)


def embedded(page: str) -> dict:
    return json.loads(DATA_RE.search(page).group(1))


class ConsoleBase(unittest.TestCase):
    mode = "pitch"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LLM_PROVIDER": "mock"})
        p.start()
        self.addCleanup(p.stop)
        for k in ("HUNTER_API_KEY", "APOLLO_API_KEY", "SLACK_WEBHOOK_URL", "HUBSPOT_TOKEN"):
            os.environ.pop(k, None)
        for target, val in (("fetch", fake_fetch), ("PAUSE_S", 0)):
            q = mock.patch.object(web, target, val)
            q.start()
            self.addCleanup(q.stop)
        self.cfg = load_config("demo", root=REPO, data_root=Path(self.tmp.name))
        self.cfg.data["input_csv"] = str(FIX / "accounts.csv")
        self.cfg.data["dashboard"] = {"mode": self.mode}
        self.m = run_batch(self.cfg, dry_run=True)
        self.path = self.cfg.out_dir / "console.html"

    def page(self) -> str:
        return self.path.read_text(encoding="utf-8")


class PitchTests(ConsoleBase):
    def test_no_internals_or_duration(self):
        full = self.page()
        page = content(full)
        d = embedded(page)
        self.assertEqual(d["mode"], "pitch")
        self.assertNotIn("ops", d)
        for bad in (str(self.cfg.out_dir), str(self.tmp.name), str(FIX), "payloads/", ".db", ".csv", "elapsed",
                    "seconds", "briefs/", "stages", "provider_fills"):
            self.assertNotIn(bad, page, bad)
        self.assertEqual(full.count("AI: mock"), 1)
        self.assertNotIn("gemini", page.lower())
        self.assertEqual(d["stats"]["rows_in"], 4)
        self.assertEqual(d["stats"]["dups"], 1)

    def test_offline_and_structure(self):
        page = self.page()
        self.assertNotRegex(page, r"<script[^>]+src=|<link|<img|<iframe|@import|url\(")
        self.assertNotRegex(page, r"""(src|href|action)\s*=\s*["']?(https?:)?//""")
        code = "".join(re.findall(r"<style>.*?</style>|<script>.*?</script>", page, re.S))
        self.assertNotIn("http", code)  # no URL literals in the page's own CSS and code
        self.assertEqual(page.count("<script"), 2)  # the data block and the code
        d = embedded(page)
        self.assertFalse(d["feedback"])
        self.assertNotIn('data-view="feedback"', page)
        self.assertEqual({r["label"] for r in d["sinks"]} >= {"Call list export", "Slack alert"}, True)
        self.assertTrue(all(s["mode"] in ("file", "dry-run", "off") for s in d["sinks"]))
        self.assertTrue(d["rules"] and all(r["points"].startswith(("+", "-")) for r in d["rules"]))
        a = d["accounts"][0]
        for k in ("owner", "hiring", "check", "industry", "country"):
            self.assertIn(k, a)
        self.assertEqual({x["check"] for x in d["accounts"]}, {"ok"})  # mock briefs pass their check
        self.assertIn("needs review", d["notes"]["briefs"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_javascript_parses(self):
        page = self.page()
        js = re.findall(r"<script>(.*?)</script>", page, re.S)[0]
        f = Path(self.tmp.name) / "c.js"
        f.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_feedback_view_appears_after_simulate(self):
        conn = db.connect(self.cfg.db_path)
        self.assertNotIn("SIMULATED", self.page())
        outcomes.simulate(conn, 42)
        signal_report.run(self.cfg, conn)
        conn.close()
        refresh_console(self.cfg)
        page = self.page()
        self.assertTrue(embedded(page)["feedback"])
        self.assertIn("SIMULATED OUTCOMES", page)
        self.assertIn("By score reason", page)
        self.assertNotIn("gtm-kit report", page)  # command hints are ops-only

    def test_json_embedding_survives_script_tag_in_name(self):
        evil = '</script><script>alert(1)</script> & <b>'
        conn = db.connect(self.cfg.db_path)
        conn.execute("UPDATE accounts SET name = ?, why_now = ?, score_reasons = ?", (evil, evil, evil))
        conn.commit()
        conn.close()
        refresh_console(self.cfg)
        page = self.page()
        self.assertNotIn("alert(1)</script>", page)
        self.assertEqual(page.count("<script"), 2)
        d = embedded(page)
        self.assertTrue(all(a["name"] == evil and a["why"] == evil for a in d["accounts"]))


class OpsTests(ConsoleBase):
    mode = "ops"

    def test_ops_adds_internals(self):
        page = self.page()
        d = embedded(page)
        self.assertEqual(d["mode"], "ops")
        self.assertEqual(d["ops"]["out_dir"], str(self.cfg.out_dir))
        self.assertIn("stages", d["ops"])
        self.assertIsNotNone(d["ops"]["elapsed_s"])
        self.assertTrue(d["accounts"][0]["reasons_raw"])
        self.assertTrue(d["accounts"][0]["brief_path"])
        self.assertNotRegex(page, r"<script[^>]+src=|<link|<img")


class InstallApiTests(unittest.TestCase):
    def test_load_config_by_name_and_path_and_root(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "configs").mkdir()
            shutil.copy(REPO / "configs" / "demo.json", Path(t) / "configs" / "x.json")
            with mock.patch.dict(os.environ, {"GTM_KIT_ROOT": t}):
                self.assertEqual(project_root(), Path(t).resolve())
                cfg = load_config("x")
                self.assertEqual((cfg.name, cfg.out_dir), ("x", Path(t).resolve() / "out" / "x"))
                self.assertEqual(load_config(str(Path(t) / "configs" / "x.json")).name, "x")
                self.assertEqual(load_config("configs/x.json").name, "x")  # relative to the root
            self.assertEqual(load_config("x", root=t).root, Path(t).resolve())
            with self.assertRaises(ConfigError):
                load_config("nope", root=t)
            with self.assertRaises(ConfigError):
                load_config("../x", root=t)  # not a plain name and not a .json path


if __name__ == "__main__":
    unittest.main()
