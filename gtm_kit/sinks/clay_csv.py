"""Clay import CSV: one row per account, ready to drop into a Clay table (Import > CSV).

In Clay, add these as the table's input columns, then add enrichment or AI columns on top. The
`domain` column is the natural identifier for Clay's company enrichments.
"""
from __future__ import annotations

from gtm_kit.sinks import result, write_csv, write_payload

COLUMNS = ["domain", "company_name", "score", "why_now", "owner", "hiring_signal", "signal_text",
           "country", "industry", "has_page", "brief_path"]


def run(cfg, accounts: list[dict], dry_run: bool) -> dict:
    data = [[a["domain"], a.get("name"), a.get("score"), a.get("why_now"), a.get("owner"),
             a.get("hiring_signal"), a.get("signal_text") or "", a.get("country_guess"),
             a.get("industry_guess"), a.get("has_page"), a.get("brief_path") or ""] for a in accounts]
    n = write_csv(cfg.out_dir / "clay_import.csv", COLUMNS, data)
    payload = write_payload(cfg, "clay_csv", {"file": "clay_import.csv", "rows": n, "columns": COLUMNS})
    return result("clay_csv", "file", True, f"{n} rows -> clay_import.csv", payload)
