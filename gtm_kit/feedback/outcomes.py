"""Outcome log: what happened to each account after it was called (contacted, replied, meeting...).

Stages are ordered contacted < replied < meeting < opportunity < won. `lost` and `no_response` are
terminal negatives; for funnel counts they mean "was contacted". Each row snapshots the account's
score and score_reasons at insert time (score_at_contact / reasons_at_contact), so the signal report
analyses what the rep saw, not what the score became later.

Feeds: `run.py outcome`, `run.py outcomes-import` (CSV), `POST /outcome`, or `simulate` (demo only,
rows labelled source="simulated"). Never raises on bad rows: import reports them.
"""
from __future__ import annotations

import csv
import logging
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gtm_kit.core.normalise import normalise_domain

log = logging.getLogger(__name__)

STAGES = ["contacted", "replied", "meeting", "opportunity", "won"]
NEGATIVE = ["lost", "no_response"]
ALL_STAGES = STAGES + NEGATIVE
SIMULATED = "simulated"


def funnel_rank(stage: str) -> int:
    """Funnel depth: contacted 1 ... won 5; lost / no_response count as contacted (1)."""
    return STAGES.index(stage) + 1 if stage in STAGES else 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log_outcome(conn, domain: str, stage: str, note: str = "", source: str = "manual",
                at: str | None = None) -> dict:
    """Insert one outcome row. Raises ValueError on an unknown stage or empty domain.

    An unknown domain (not in the accounts table) is stored but logged as a warning; the report
    leaves such rows out because they have no score to analyse.
    """
    stage = (stage or "").strip().lower()
    if stage not in ALL_STAGES:
        raise ValueError(f"unknown stage {stage!r}; use one of {ALL_STAGES}")
    d = normalise_domain(domain)
    if not d:
        raise ValueError("domain is empty")
    acct = conn.execute("SELECT score, score_reasons FROM accounts WHERE domain = ?", (d,)).fetchone()
    if acct is None:
        log.warning("outcome for unknown domain %s (not in accounts); stored anyway", d)
    row = {"domain": d, "stage": stage, "at": at or _now(), "note": note or "", "source": source,
           "score_at_contact": acct["score"] if acct else None,
           "reasons_at_contact": acct["score_reasons"] if acct else None}
    conn.execute("INSERT INTO outcomes (domain, stage, at, note, source, score_at_contact, reasons_at_contact) "
                 "VALUES (:domain, :stage, :at, :note, :source, :score_at_contact, :reasons_at_contact)", row)
    conn.commit()
    row["known"] = acct is not None
    return row


def import_csv(conn, path) -> dict:
    """Import outcomes from a CSV with columns domain, stage, at (optional), note (optional).

    Returns {imported, skipped, errors: [{line, error}]}. Bad rows are skipped and reported.
    """
    res = {"imported": 0, "skipped": 0, "errors": []}
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            cols = [c.strip().lower() for c in (reader.fieldnames or [])]
            if "domain" not in cols or "stage" not in cols:
                res["errors"].append({"line": 1, "error": "CSV needs columns domain and stage"})
                return res
            for i, raw in enumerate(reader, start=2):
                row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
                try:
                    at = row.get("at") or None
                    if at:
                        datetime.fromisoformat(at)
                    log_outcome(conn, row.get("domain", ""), row.get("stage", ""), row.get("note", ""),
                                "csv", at)
                    res["imported"] += 1
                except ValueError as e:
                    res["skipped"] += 1
                    res["errors"].append({"line": i, "error": str(e)})
    except OSError as e:
        res["errors"].append({"line": 0, "error": f"cannot read {path}: {e}"})
    return res


def furthest_stage(conn, domain: str) -> str | None:
    """The furthest funnel stage logged for a domain; a negative if that is all there is; None if none."""
    stages = [r["stage"] for r in conn.execute(
        "SELECT stage FROM outcomes WHERE domain = ? ORDER BY id", (normalise_domain(domain),))]
    return _furthest(stages)


def _furthest(stages: list[str]) -> str | None:
    if not stages:
        return None
    pos = [s for s in stages if s in STAGES]
    if pos:
        return max(pos, key=STAGES.index)
    return stages[-1]


def by_domain(conn, include_simulated: bool = True) -> dict[str, dict]:
    """{domain: {furthest, stages, score, reasons, source}} using the first row's snapshot."""
    q = "SELECT * FROM outcomes" + ("" if include_simulated else " WHERE source != 'simulated'") + " ORDER BY id"
    out: dict[str, dict] = {}
    for r in conn.execute(q):
        o = out.setdefault(r["domain"], {"stages": [], "score": r["score_at_contact"],
                                         "reasons": r["reasons_at_contact"]})
        o["stages"].append(r["stage"])
    for o in out.values():
        o["furthest"] = _furthest(o["stages"])
    return out


def summary(conn) -> dict:
    """Counts for metrics and the console banner."""
    rows = [dict(r) for r in conn.execute("SELECT stage, source FROM outcomes")]
    by_stage: dict[str, int] = {}
    for r in rows:
        by_stage[r["stage"]] = by_stage.get(r["stage"], 0) + 1
    sim = sum(1 for r in rows if r["source"] == SIMULATED)
    return {"total": len(rows), "simulated": sim, "real": len(rows) - sim, "by_stage": by_stage}


def simulate(conn, seed: int = 42) -> dict:
    """Write CLEARLY LABELLED fake outcomes (source="simulated") for every scored account. Demo only.

    Deterministic for a given seed and account table: each domain gets its own random stream, and
    odds depend mildly on the account's reasons (hiring signal and a missing public page convert
    better), so the report has something to find. Earlier simulated rows are replaced; real rows
    are never touched.
    """
    conn.execute("DELETE FROM outcomes WHERE source = ?", (SIMULATED,))
    conn.commit()
    base = datetime(2026, 1, 5, tzinfo=timezone.utc)
    n_accounts = n_rows = 0
    for a in conn.execute("SELECT domain, score, hiring_signal, has_page FROM accounts "
                          "WHERE score IS NOT NULL ORDER BY domain").fetchall():
        rng = random.Random(f"{seed}:{a['domain']}")
        boost = 0.25 * bool(a["hiring_signal"]) + 0.12 * (not a["has_page"])
        seq = ["contacted"]
        if rng.random() < 0.30 + boost:
            seq.append("replied")
            if rng.random() < 0.40 + boost:
                seq.append("meeting")
                if rng.random() < 0.50:
                    seq.append("opportunity")
                    if rng.random() < 0.30:
                        seq.append("won")
            elif rng.random() < 0.5:
                seq.append("lost")
        elif rng.random() < 0.6:
            seq.append("no_response")
        for i, stage in enumerate(seq):
            at = (base + timedelta(days=rng.randint(0, 20) + 3 * i)).isoformat(timespec="seconds")
            log_outcome(conn, a["domain"], stage, "simulated demo data", SIMULATED, at)
            n_rows += 1
        n_accounts += 1
    log.warning("SIMULATED OUTCOMES written: %d rows for %d accounts (seed %s); demo data only",
                n_rows, n_accounts, seed)
    return {"accounts": n_accounts, "rows": n_rows, "seed": seed}
