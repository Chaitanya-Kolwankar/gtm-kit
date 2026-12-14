"""Outcome log, lift math, min-sample gating, suggested weights and the suggested config file."""
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from gtm_kit.core import db
from gtm_kit.core.config import load_client
from gtm_kit.feedback import outcomes, settings, signal_report
from gtm_kit.score import rules

ROOT = Path(__file__).resolve().parents[1]


def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_db(conn)
    return conn


def seed(cfg, conn):
    """20 scored accounts: 10 with a hiring signal (7 meetings), 10 without (1 meeting); 3 with a fetch error."""
    for i in range(20):
        hiring = i < 10
        a = {"domain": f"co{i}.de", "industry_guess": "fintech", "country_guess": "DE", "has_page": 1,
             "hiring_signal": int(hiring), "signal_text": "CISO" if hiring else None,
             "fetch_error": "HTTP 403" if i in (10, 11, 12) else None}
        score, reasons = rules.score_account(cfg, a)
        db.upsert(conn, a["domain"], {**a, "score": score, "score_reasons": "; ".join(reasons), "owner": "Rep A"})
        outcomes.log_outcome(conn, a["domain"], "contacted")
        if i < 7 or i == 10:
            outcomes.log_outcome(conn, a["domain"], "replied")
            outcomes.log_outcome(conn, a["domain"], "meeting")


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        self.conn = mem_conn()
        self.addCleanup(self.conn.close)

    def test_stage_validation_and_furthest(self):
        with self.assertRaises(ValueError):
            outcomes.log_outcome(self.conn, "a.com", "demo_booked")
        with self.assertRaises(ValueError):
            outcomes.log_outcome(self.conn, "  ", "meeting")
        outcomes.log_outcome(self.conn, "https://www.A.com/x", "replied")
        outcomes.log_outcome(self.conn, "a.com", "meeting")
        outcomes.log_outcome(self.conn, "a.com", "lost")
        self.assertEqual(outcomes.furthest_stage(self.conn, "a.com"), "meeting")
        outcomes.log_outcome(self.conn, "b.com", "no_response")
        self.assertEqual(outcomes.furthest_stage(self.conn, "b.com"), "no_response")
        self.assertIsNone(outcomes.furthest_stage(self.conn, "c.com"))

    def test_unknown_domain_is_warned_not_refused(self):
        with self.assertLogs("gtm_kit.feedback.outcomes", "WARNING"):
            row = outcomes.log_outcome(self.conn, "ghost.example", "contacted")
        self.assertFalse(row["known"])

    def test_snapshot_at_contact(self):
        db.upsert(self.conn, "a.com", {"score": 7, "score_reasons": "old reason (+7)"})
        outcomes.log_outcome(self.conn, "a.com", "contacted")
        db.upsert(self.conn, "a.com", {"score": 2, "score_reasons": "new reason (+2)"})
        r = self.conn.execute("SELECT score_at_contact, reasons_at_contact FROM outcomes").fetchone()
        self.assertEqual((r[0], r[1]), (7, "old reason (+7)"))

    def test_import_csv_reports_bad_rows(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "o.csv"
            p.write_text("domain,stage,at,note\nhttps://www.ok.com/a,Meeting,2026-01-02T10:00:00,good\n"
                         "bad.com,booked,,\n,meeting,,\nx.com,replied,not-a-date,\ny.com,replied,,\n", encoding="utf-8")
            res = outcomes.import_csv(self.conn, p)
            self.assertEqual((res["imported"], res["skipped"]), (2, 3))
            self.assertEqual([e["line"] for e in res["errors"]], [3, 4, 5])
            self.assertEqual(outcomes.furthest_stage(self.conn, "ok.com"), "meeting")
            self.assertEqual(outcomes.import_csv(self.conn, Path(t) / "missing.csv")["imported"], 0)
            (Path(t) / "nocols.csv").write_text("a,b\n1,2\n", encoding="utf-8")
            self.assertTrue(outcomes.import_csv(self.conn, Path(t) / "nocols.csv")["errors"])

    def test_simulate_is_deterministic_labelled_and_replaceable(self):
        cfg = load_client("demo")
        seed(cfg, self.conn)
        self.conn.execute("DELETE FROM outcomes")
        outcomes.log_outcome(self.conn, "co0.de", "meeting", source="manual")
        outcomes.simulate(self.conn, 42)
        first = [tuple(r) for r in self.conn.execute("SELECT domain, stage FROM outcomes WHERE source='simulated' ORDER BY id")]
        outcomes.simulate(self.conn, 42)
        again = [tuple(r) for r in self.conn.execute("SELECT domain, stage FROM outcomes WHERE source='simulated' ORDER BY id")]
        self.assertEqual(first, again)
        s = outcomes.summary(self.conn)
        self.assertEqual(s["real"], 1)
        self.assertEqual(s["simulated"], len(first))


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_client("demo")
        self.conn = mem_conn()
        self.addCleanup(self.conn.close)
        seed(self.cfg, self.conn)
        self.rep = signal_report.analyse(self.cfg, self.conn)

    def reason(self, rid):
        return next(g for g in self.rep["by_reason"] if g["id"] == rid)

    def test_reason_ids_parse_stored_text(self):
        score, reasons = rules.score_account(self.cfg, {"industry_guess": "fintech", "country_guess": "SE",
                                                        "has_page": 0, "hiring_signal": 1,
                                                        "signal_text": "CISO; SOC 2 lead"})
        ids = rules.reason_ids(self.cfg, "; ".join(reasons))
        self.assertEqual(set(ids), {"industry:fintech", "page_missing", "geo_other", "hiring_signal"})

    def test_lift_math(self):
        self.assertEqual(self.rep["overall"]["n"], 20)
        self.assertEqual(self.rep["overall"]["meeting_rate"], 0.4)  # 8 of 20
        h = self.reason("hiring_signal")
        self.assertEqual((h["n"], h["meetings"], h["meeting_rate"], h["lift"]), (10, 7, 0.7, 1.75))
        self.assertEqual(h["verdict"], "scale")
        self.assertEqual(self.reason("industry:fintech")["lift"], 1.0)
        self.assertEqual(self.rep["funnel"]["meeting"], 8)

    def test_min_sample_gating(self):
        fe = self.reason("fetch_error")
        self.assertEqual(fe["n"], 3)
        self.assertEqual(fe["verdict"], "too few to judge")
        self.assertNotIn("fetch_error", [s["rule"] for s in self.rep["suggestions"]])

    def test_suggested_weight_and_clamp(self):
        s = next(x for x in self.rep["suggestions"] if x["rule"] == "hiring_signal")
        self.assertEqual((s["current"], s["suggested"]), (5, 9))  # 5 x 1.75 = 8.75
        fb = settings.get(self.cfg)
        self.assertEqual(signal_report.suggest_weight(5, 10.0, fb), 10)  # clamped to 2x
        self.assertEqual(signal_report.suggest_weight(4, 0.01, fb), 2)  # clamped to 0.5x
        self.assertEqual(signal_report.suggest_weight(0, 2.0, fb), 0)

    def test_simulated_banner_and_no_mixing(self):
        self.assertFalse(self.rep["simulated"])
        self.conn.execute("UPDATE outcomes SET source = 'simulated'")
        self.assertTrue(signal_report.analyse(self.cfg, self.conn)["simulated"])
        outcomes.log_outcome(self.conn, "co1.de", "contacted", source="manual")  # one real row: analyse only real
        rep = signal_report.analyse(self.cfg, self.conn)
        self.assertFalse(rep["simulated"])
        self.assertEqual(rep["overall"]["n"], 1)
        self.assertGreater(rep["rows"]["ignored_simulated"], 0)

    def test_apply_writes_suggested_file_and_leaves_main_config(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "configs").mkdir()
            shutil.copy(ROOT / "configs" / "demo.json", Path(t) / "configs" / "demo.json")
            main = (Path(t) / "configs" / "demo.json").read_bytes()
            cfg = load_client("demo", root=t, data_root=t)
            path = signal_report.apply_suggestions(cfg, self.rep)
            self.assertEqual(path.name, "demo.suggested.json")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["scoring"]["hiring_signal_points"], 9)
            self.assertIn("_suggested", data)
            self.assertEqual((Path(t) / "configs" / "demo.json").read_bytes(), main)

    def test_markdown_mentions_simulated(self):
        self.rep["simulated"] = True
        self.assertIn("SIMULATED OUTCOMES", signal_report.to_markdown(self.rep))


if __name__ == "__main__":
    unittest.main()
