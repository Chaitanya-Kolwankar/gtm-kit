"""SQLite account table (one row per domain, upserts only) plus the outcomes log; columns added by a schema list.

To add a column to every future database, append it to COLUMNS. `init_db` runs ALTER TABLE for
any column an older database file is missing, so there is no migration script to maintain.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

COLUMNS: list[tuple[str, str]] = [
    ("input_raw", "TEXT"), ("source", "TEXT"), ("final_url", "TEXT"), ("name", "TEXT"),
    ("description", "TEXT"), ("industry_guess", "TEXT"), ("country_guess", "TEXT"),
    ("has_page", "INTEGER"), ("page_url", "TEXT"), ("fetch_error", "TEXT"), ("fetched_at", "TEXT"),
    ("careers_url", "TEXT"), ("hiring_signal", "INTEGER"), ("signal_text", "TEXT"),
    ("signal_checked_at", "TEXT"),
    ("contact_name", "TEXT"), ("contact_title", "TEXT"), ("contact_email", "TEXT"),
    ("enrich_sources", "TEXT"),
    ("score", "INTEGER"), ("score_reasons", "TEXT"), ("why_now", "TEXT"), ("scored_at", "TEXT"),
    ("owner", "TEXT"), ("brief_path", "TEXT"), ("updated_at", "TEXT"),
    # source text the brief is checked against (homepage text, max 20k chars) and the check result
    ("source_text", "TEXT"), ("brief_prompt_version", "TEXT"),
    ("brief_check_status", "TEXT"), ("brief_check_issues", "TEXT"), ("brief_checked_at", "TEXT"),
]
# Feedback: one row per thing that happened to an account. score_at_contact / reasons_at_contact
# are the account's score and score_reasons copied at insert time, so analysis uses what the rep saw.
OUTCOME_COLUMNS: list[tuple[str, str]] = [
    ("domain", "TEXT"), ("stage", "TEXT"), ("at", "TEXT"), ("note", "TEXT"), ("source", "TEXT"),
    ("score_at_contact", "INTEGER"), ("reasons_at_contact", "TEXT"),
]
COLUMN_NAMES = [c for c, _ in COLUMNS]


def connect(path: Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create the table if needed and add any missing columns."""
    conn.execute("CREATE TABLE IF NOT EXISTS accounts (domain TEXT PRIMARY KEY)")
    have = {r["name"] for r in conn.execute("PRAGMA table_info(accounts)")}
    for col, typ in COLUMNS:
        if col not in have:
            conn.execute(f"ALTER TABLE accounts ADD COLUMN {col} {typ}")
    conn.execute("CREATE TABLE IF NOT EXISTS outcomes (id INTEGER PRIMARY KEY AUTOINCREMENT)")
    have = {r["name"] for r in conn.execute("PRAGMA table_info(outcomes)")}
    for col, typ in OUTCOME_COLUMNS:
        if col not in have:
            conn.execute(f"ALTER TABLE outcomes ADD COLUMN {col} {typ}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_outcomes_domain ON outcomes(domain)")
    conn.commit()


def upsert(conn: sqlite3.Connection, domain: str, fields: dict) -> None:
    """Insert or update only the given fields (unknown keys and keys starting '_' are ignored)."""
    data = {k: v for k, v in fields.items() if k in COLUMN_NAMES}
    data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cols = ["domain"] + list(data)
    ph = ", ".join(f":{c}" for c in cols)
    upd = ", ".join(f"{c} = excluded.{c}" for c in data)
    conn.execute(f"INSERT INTO accounts ({', '.join(cols)}) VALUES ({ph}) "
                 f"ON CONFLICT(domain) DO UPDATE SET {upd}", {"domain": domain, **data})
    conn.commit()


def get(conn: sqlite3.Connection, domain: str) -> dict | None:
    r = conn.execute("SELECT * FROM accounts WHERE domain = ?", (domain,)).fetchone()
    return dict(r) if r else None


def ranked(conn: sqlite3.Connection, domains: list[str] | None = None) -> list[dict]:
    """Accounts best first (score, then no-page, then domain). Optionally only the given domains."""
    rows = [dict(r) for r in conn.execute("SELECT * FROM accounts")]
    if domains is not None:
        keep = set(domains)
        rows = [r for r in rows if r["domain"] in keep]
    rows.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -99),
                             r["has_page"] or 0, r["domain"]))
    return rows
