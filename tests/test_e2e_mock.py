"""End-to-end run on local fixture HTML: no network, no API keys, mock LLM, dry-run sinks."""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

from gtm_kit.core import db
from gtm_kit.core import http as web
from gtm_kit.core.config import load_client
from gtm_kit.inbound.server import make_handler
from gtm_kit.inbound.triage import process_lead
from gtm_kit.feedback import outcomes, signal_report
from gtm_kit.pipeline import refresh_console, run_batch

FIX = Path(__file__).parent / "fixtures"


class FakeResp:
    def __init__(self, url, text, status=200):
        self.url, self.text, self.status_code = url, text, status


def fake_fetch(url, timeout=15, retries=1):
    u = urlparse(url)
    host = (u.hostname or "").removeprefix("www.")
    if not (FIX / host).is_dir():
        return None, "ConnectionError: offline (test)"
    name = u.path.strip("/") or "index"
    f = FIX / host / f"{name}.html"
    if f.exists():
        return FakeResp(f"https://{host}{u.path or '/'}", f.read_text(encoding="utf-8")), None
    return FakeResp(url, "", 404), "HTTP 404"


class E2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"LLM_PROVIDER": "mock"}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        for k in ("HUNTER_API_KEY", "APOLLO_API_KEY", "SLACK_WEBHOOK_URL", "HUBSPOT_TOKEN"):
            os.environ.pop(k, None)
        for target, val in (("fetch", fake_fetch), ("PAUSE_S", 0)):
            q = mock.patch.object(web, target, val)
            q.start()
            self.addCleanup(q.stop)
        self.cfg = load_client("demo", root=Path(__file__).resolve().parents[1], data_root=Path(self.tmp.name))
        self.cfg.data["input_csv"] = str(FIX / "accounts.csv")

    def test_batch_then_inbound_then_server(self):
        m = run_batch(self.cfg, dry_run=True)
        self.assertEqual((m["rows_in"], m["duplicates_removed"], m["unique"]), (4, 1, 3))
        self.assertEqual(m["fetch_failed"], 0)
        self.assertGreaterEqual(m["hiring_signals"], 1)
        self.assertEqual(m["briefs_written"], 3)
        self.assertEqual((m["briefs_checked"], m["brief_check_pass_rate"]), (3, 1.0))  # mock briefs are clean
        self.assertEqual(m["outcomes"]["total"], 0)
        self.assertFalse((self.cfg.out_dir / "signal_report.md").exists())  # no outcomes, no report
        self.assertEqual(m["llm"]["provider"], "mock")
        out = self.cfg.out_dir
        for f in ("console.html", "metrics.json", "clay_import.csv", "sequencer_import.csv",
                  "payloads/slack.json", "payloads/crm_hubspot.json", "payloads/call_list_csv.json"):
            self.assertTrue((out / f).exists(), f)
        self.assertTrue(all(s["mode"] in ("file", "dry-run") for s in m["sinks"]))
        conn = db.connect(self.cfg.db_path)
        rows = db.ranked(conn)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["owner"] and r["score"] is not None and r["why_now"] for r in rows))
        self.assertEqual({r["domain"]: r["owner"] for r in rows}["acme-sec.example"], "Rep A (DACH)")
        self.assertEqual({r["domain"]: r["has_page"] for r in rows}["betapay.example"], 1)
        # mock contact is clearly fake and attributed to the mock provider
        self.assertEqual(json.loads(rows[0]["enrich_sources"])["contact_email"], "mock")
        self.assertTrue(rows[0]["contact_email"].endswith(".invalid"))
        # idempotent re-run: still 3 rows
        run_batch(self.cfg, dry_run=True)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0], 3)
        conn.close()
        # limit
        self.assertEqual(run_batch(self.cfg, dry_run=True, limit=1)["processed"], 1)

        lead = process_lead(self.cfg, {"email": "jane@acme-sec.example", "name": "Jane"}, dry_run=True)
        self.assertFalse(lead["skipped"])
        self.assertTrue(lead["alerted"])
        self.assertIsInstance(lead["time_to_alert_ms"], int)
        self.assertEqual(lead["owner"], "Rep A (DACH)")
        self.assertTrue((out / "payloads/slack_inbound.json").exists())
        free = process_lead(self.cfg, {"email": "someone@gmail.com"}, dry_run=True)
        self.assertTrue(free["skipped"])
        self.assertIn("free-mail", free["reason"])
        self.assertFalse(process_lead(self.cfg, {"email": "nope"})["alerted"])

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler("demo", False, data_root=Path(self.tmp.name)))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        h = json.load(urllib.request.urlopen(f"{base}/health", timeout=10))
        self.assertTrue(h["ok"])
        req = urllib.request.Request(f"{base}/lead", data=json.dumps({"email": "x@betapay.example"}).encode(),
                                     headers={"Content-Type": "application/json"})
        self.assertEqual(json.load(urllib.request.urlopen(req, timeout=30))["domain"], "betapay.example")

        # POST /outcome logs a row; a bad stage is a 400, not a crash
        req = urllib.request.Request(f"{base}/outcome", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"domain": "https://www.betapay.example/x", "stage": "meeting",
                                                      "note": "from webhook"}).encode())
        self.assertEqual(json.load(urllib.request.urlopen(req, timeout=10)),
                         {"ok": True, "domain": "betapay.example", "stage": "meeting"})
        bad = urllib.request.Request(f"{base}/outcome", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"domain": "betapay.example", "stage": "dinner"}).encode())
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(bad, timeout=10)
        self.assertEqual(ctx.exception.code, 400)
        ctx.exception.close()

        # feedback loop: simulate -> report -> console. Real rows exist (the POST), so remove them first.
        conn = db.connect(self.cfg.db_path)
        conn.execute("DELETE FROM outcomes")
        conn.commit()
        outcomes.simulate(conn, 42)
        rep = signal_report.run(self.cfg, conn)
        conn.close()
        self.assertTrue(rep["simulated"])
        self.assertTrue((out / "signal_report.md").exists() and (out / "signal_report.json").exists())
        refresh_console(self.cfg)
        page = (out / "console.html").read_text(encoding="utf-8")
        self.assertIn('"feedback": true', page)
        self.assertIn("SIMULATED OUTCOMES", page)
        self.assertNotIn("http://", page.replace("http://127.0.0.1", ""))  # offline: no external resources


if __name__ == "__main__":
    unittest.main()

