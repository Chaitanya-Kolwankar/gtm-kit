"""Sequencer import CSV (Instantly / Smartlead style). Nothing is sent: this is a file handoff.

Columns: email, first_name, last_name, company_name, website, title, opener. `opener` is the
why-now line, usable as a custom variable in the first email. Accounts without a contact email
are skipped. Contacts from the mock provider carry a .invalid email and must not be imported.
"""
from __future__ import annotations

from gtm_kit.sinks import result, write_csv, write_payload

COLUMNS = ["email", "first_name", "last_name", "company_name", "website", "title", "opener", "domain"]


def run(cfg, accounts: list[dict], dry_run: bool) -> dict:
    data, skipped = [], 0
    for a in accounts:
        email = a.get("contact_email")
        if not email:
            skipped += 1
            continue
        parts = (a.get("contact_name") or "").split()
        data.append([email, parts[0] if parts else "", " ".join(parts[1:]), a.get("name"),
                     a.get("final_url") or f"https://{a['domain']}", a.get("contact_title") or "",
                     a.get("why_now") or "", a["domain"]])
    n = write_csv(cfg.out_dir / "sequencer_import.csv", COLUMNS, data)
    payload = write_payload(cfg, "sequencer_csv", {"file": "sequencer_import.csv", "rows": n,
                                                    "skipped_no_email": skipped, "columns": COLUMNS})
    return result("sequencer_csv", "file", True, f"{n} rows, {skipped} skipped (no email)", payload)
