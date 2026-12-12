"""Batch pipeline: sources -> enrich -> score -> route -> research -> sinks -> metrics -> console.

Every stage is wrapped: a failure is logged loudly and the run continues with what it has. The
same `process_account` and `score_and_route` functions serve inbound triage, so a form lead and a
CSV row go through identical logic. Re-running is safe: accounts are upserted by domain.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from gtm_kit.core import db
from gtm_kit.core import http as web
from gtm_kit.core import llm
from gtm_kit.core import log as logsetup
from gtm_kit.core.config import Config, load_client
from gtm_kit.enrich import waterfall
from gtm_kit.reporting import console, metrics
from gtm_kit.feedback import outcomes, signal_report
from gtm_kit.research import brief, brief_check
from gtm_kit.score import routing, rules, why_now
from gtm_kit.sinks import run_all
from gtm_kit.sources import careers, csv_in, homepage, page_probe

log = logging.getLogger("pipeline")


def process_account(cfg: Config, domain: str, raw: str, use_llm: bool = True, source: str = "batch",
                    providers: list | None = None, preset: dict | None = None) -> tuple[dict, dict]:
    """Fetch, probe, check careers and enrich one domain. Returns (account, enrichment_trace).

    `preset` fields (e.g. the contact from an inbound form) are kept; providers only fill gaps.
    """
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    acct: dict = {"domain": domain, "input_raw": raw, "source": source, "fetched_at": now, **(preset or {})}
    h = homepage.fetch(domain)
    acct["final_url"], acct["fetch_error"], acct["_page"] = h["final_url"], h["error"], h["page"]
    acct["source_text"] = (h["page"]["text"] or "")[:20000] if h["page"] else None  # brief check source
    links = h["page"]["links"] if h["page"] else []
    if h["page"] is not None:
        acct.update(page_probe.probe(cfg, domain, links))
    else:
        acct.update({"has_page": 0, "page_url": None})
    acct.update(careers.check(cfg, domain, links))
    trace = waterfall.run(cfg, acct, providers if providers is not None else waterfall.build(cfg, use_llm))
    acct["enrich_sources"] = json.dumps(trace["filled"])
    return acct, trace


def score_and_route(cfg: Config, acct: dict, use_llm: bool = True) -> tuple[dict, bool]:
    """Score, write the why-now line and pick the owner. Returns (fields, llm_ok)."""
    score, reasons = rules.score_account(cfg, acct)
    why, llm_ok = why_now.make(cfg, acct, reasons, use_llm)
    fields = {"score": score, "score_reasons": "; ".join(reasons), "why_now": why,
              "owner": routing.assign(cfg, acct),
              "scored_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return fields, llm_ok


def _stage(name: str, fn, default, timings: dict):
    t0 = time.time()
    try:
        return fn()
    except Exception:
        log.exception("STAGE FAILED: %s", name)
        return default
    finally:
        timings[name] = round(time.time() - t0, 2)


def run_batch(client: str | Config, dry_run: bool = True, limit: int | None = None, use_llm: bool = True,
              root=None, data_root=None) -> dict:
    """Run the whole pipeline for one client and return the metrics summary dict."""
    cfg = client if isinstance(client, Config) else load_client(client, root=root, data_root=data_root)
    logsetup.setup(cfg.out_dir)
    t0 = time.time()
    log.info("client=%s dry_run=%s limit=%s llm=%s/%s", cfg.name, dry_run, limit,
             llm.provider(), llm.model())
    conn = db.connect(cfg.db_path)
    timings: dict = {}
    traces: dict[str, dict] = {}
    failed_domains: list[str] = []

    # 1. sources + enrich (per account)
    def ingest():
        domains, rows_in = csv_in.load(cfg.input_csv_path)
        unique = len(domains)
        if limit:
            domains = domains[:limit]
        providers = waterfall.build(cfg, use_llm)
        for i, (domain, raw) in enumerate(domains):
            if i:
                web.pause()
            try:
                acct, trace = process_account(cfg, domain, raw, use_llm, "batch", providers)
                db.upsert(conn, domain, acct)
                traces[domain] = trace
                if acct.get("fetch_error"):
                    failed_domains.append(domain)
                log.info("%s fetch=%s hiring=%s page=%s filled=%s", domain, acct.get("fetch_error") or "ok",
                         acct.get("hiring_signal"), acct.get("has_page"), list(trace["filled"]))
            except Exception:
                log.exception("ACCOUNT FAILED: %s", domain)
                failed_domains.append(domain)
        return {"rows_in": rows_in, "unique": unique, "domains": [d for d, _ in domains]}

    ing = _stage("ingest+enrich", ingest, {"rows_in": 0, "unique": 0, "domains": []}, timings)
    domains = ing["domains"]

    # 2. score + route
    llm_stats = {"ok": 0, "failed": 0}

    def score():
        for a in db.ranked(conn, domains):
            try:
                fields, llm_ok = score_and_route(cfg, a, use_llm)
                db.upsert(conn, a["domain"], fields)
                llm_stats["ok" if llm_ok else "failed"] += int(use_llm)
            except Exception:
                log.exception("SCORING FAILED: %s", a["domain"])

    _stage("score+route", score, None, timings)
    ranked = db.ranked(conn, domains)

    # 3. research briefs for the top N
    top_n = int(cfg.get("top_n_briefs", 5))
    br = _stage("briefs", lambda: brief.run_briefs(cfg, conn, ranked, top_n, use_llm),
                {"requested": 0, "written": 0, "skipped": 0}, timings)
    ranked = db.ranked(conn, domains)

    # 3b. check briefs against their source (marks "needs review", never blocks)
    fresh = [a for a in ranked if a["domain"] in set(br.get("domains", []))]  # briefs written in this run
    bc = _stage("brief_check", lambda: brief_check.run(cfg, conn, fresh, use_llm),
                {"checked": 0, "passed": 0, "failed": 0, "pass_rate": None}, timings)
    ranked = db.ranked(conn, domains)

    # 4. sinks
    sinks = _stage("sinks", lambda: run_all(cfg, ranked, dry_run), [], timings)

    # 5. metrics + console
    elapsed = time.time() - t0
    m = metrics.compute(cfg, ranked, {
        "rows_in": ing["rows_in"], "unique": ing["unique"], "processed": len(domains), "traces": traces,
        "failed_domains": failed_domains, "briefs": br, "llm": llm_stats, "elapsed_s": elapsed,
        "stages": timings, "sinks": sinks, "dry_run": dry_run, "use_llm": use_llm,
        "providers": cfg["enrichment"]["providers"], "brief_checks": bc,
        "outcomes": _stage("outcomes", lambda: outcomes.summary(conn), None, timings)})
    _stage("metrics", lambda: metrics.write(cfg, m), None, timings)
    rep = _stage("signal_report", lambda: signal_report.run(cfg, conn), None, timings)  # only if outcomes exist
    path = _stage("console", lambda: console.build(cfg, ranked, m, rep), None, timings)
    m["console"] = str(path) if path else None
    log.info("=== SUMMARY === %s", metrics.one_line(m))
    conn.close()
    return m


def refresh_console(cfg: Config) -> str | None:
    """Rebuild console.html from the database and the last metrics.json (after outcomes or brief checks change)."""
    try:
        m = json.loads((cfg.out_dir / "metrics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("no metrics.json yet; run `batch` first to build the console")
        return None
    conn = db.connect(cfg.db_path)
    try:
        domains = [d for d, _ in csv_in.load(cfg.input_csv_path)[0]] if cfg.input_csv_path.exists() else None
        ranked = db.ranked(conn, domains)
        m["brief_check_pass_rate"] = _pass_rate(ranked)
        m["outcomes"] = outcomes.summary(conn)
        rep = signal_report.run(cfg, conn)
        path = console.build(cfg, ranked, m, rep)
        metrics.write(cfg, m)
        return str(path)
    finally:
        conn.close()


def _pass_rate(accounts: list[dict]) -> float | None:
    checked = [a for a in accounts if a.get("brief_check_status")]
    return round(sum(a["brief_check_status"] == "pass" for a in checked) / len(checked), 3) if checked else None
