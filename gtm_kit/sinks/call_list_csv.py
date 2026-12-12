"""Call list CSV: the ranked list a BDR works from, with reasons, owner, signal and brief link."""
from __future__ import annotations

from datetime import date

from gtm_kit.sinks import result, write_csv, write_payload

COLUMNS = ["rank", "domain", "name", "country", "industry", "has_page", "hiring_signal", "signal_text",
           "owner", "score", "score_reasons", "why_now", "contact_name", "contact_title", "contact_email",
           "brief", "brief_status", "fetch_error"]


def rows(accounts: list[dict]) -> list[list]:
    return [[i, a["domain"], a.get("name"), a.get("country_guess"), a.get("industry_guess"),
             a.get("has_page"), a.get("hiring_signal"), a.get("signal_text") or "", a.get("owner"),
             a.get("score"), a.get("score_reasons"), a.get("why_now"), a.get("contact_name") or "",
             a.get("contact_title") or "", a.get("contact_email") or "", a.get("brief_path") or "",
             {"fail": "needs review", "pass": "checked"}.get(a.get("brief_check_status"), ""),
             a.get("fetch_error") or ""] for i, a in enumerate(accounts, 1)]


def run(cfg, accounts: list[dict], dry_run: bool) -> dict:
    name = f"call_list_{date.today().isoformat()}.csv"
    n = write_csv(cfg.out_dir / name, COLUMNS, rows(accounts))
    payload = write_payload(cfg, "call_list_csv", {"file": name, "rows": n, "columns": COLUMNS})
    return result("call_list_csv", "file", True, f"{n} rows -> {name}", payload)
