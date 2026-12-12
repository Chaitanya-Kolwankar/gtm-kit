"""Run metrics: the before/after numbers a GTM build is judged on.

Counts (rows in, duplicates, fetch ok/failed), enrichment coverage per field and per provider,
hiring signals, briefs, time per account and an hours-saved estimate against a manual baseline
(`metrics.manual_minutes_per_account` in the config; research for one account by hand).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from gtm_kit.enrich import waterfall


def compute(cfg, accounts: list[dict], ctx: dict) -> dict:
    n = len(accounts)
    unique = ctx["unique"]
    elapsed = ctx["elapsed_s"]
    fields = waterfall.fields(cfg)
    coverage = {f: {"filled": sum(1 for a in accounts if a.get(f)),
                    "pct": round(100 * sum(1 for a in accounts if a.get(f)) / n, 1) if n else 0.0}
                for f in fields}
    by_provider: dict[str, dict[str, int]] = {}
    skipped: dict[str, str] = {}
    for tr in ctx["traces"].values():
        for f, p in tr["filled"].items():
            by_provider.setdefault(p, {}).setdefault(f, 0)
            by_provider[p][f] += 1
        skipped.update(tr["skipped"])
    processed = ctx["processed"]
    baseline_min = float(cfg.get("metrics.manual_minutes_per_account", 15))
    manual_h = processed * baseline_min / 60
    return {
        "client": cfg.name,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dry_run": ctx["dry_run"],
        "llm": {"provider": _llm()[0], "model": _llm()[1], "use_llm": ctx["use_llm"],
                "why_now_llm_ok": ctx["llm"]["ok"], "why_now_fallback": ctx["llm"]["failed"]},
        "rows_in": ctx["rows_in"],
        "duplicates_removed": ctx["rows_in"] - unique,
        "unique": unique,
        "processed": processed,
        "fetch_ok": processed - len(ctx["failed_domains"]),
        "fetch_failed": len(ctx["failed_domains"]),
        "fetch_failed_domains": ctx["failed_domains"],
        "careers_checked": sum(1 for a in accounts if a.get("signal_checked_at")),
        "hiring_signals": sum(1 for a in accounts if a.get("hiring_signal")),
        "providers": ctx["providers"],
        "providers_skipped": skipped,
        "coverage": coverage,
        "provider_fills": by_provider,
        "briefs_requested": ctx["briefs"].get("requested", 0),
        "briefs_written": ctx["briefs"].get("written", 0),
        "briefs_checked": ctx.get("brief_checks", {}).get("checked", 0),
        "briefs_need_review": ctx.get("brief_checks", {}).get("failed", 0),
        "brief_check_pass_rate": ctx.get("brief_checks", {}).get("pass_rate"),
        "outcomes": ctx.get("outcomes") or {"total": 0, "simulated": 0, "real": 0, "by_stage": {}},
        "elapsed_s": round(elapsed, 1),
        "seconds_per_account": round(elapsed / processed, 1) if processed else None,
        "manual_minutes_per_account": baseline_min,
        "manual_hours_baseline": round(manual_h, 2),
        "hours_saved": round(max(manual_h - elapsed / 3600, 0), 2),
        "stages": ctx["stages"],
        "sinks": ctx["sinks"],
        "top": [{"domain": a["domain"], "name": a.get("name"), "score": a.get("score"), "owner": a.get("owner"),
                 "why_now": a.get("why_now")} for a in accounts[:5]],
    }


def _llm() -> tuple[str, str]:
    from gtm_kit.core import llm
    try:
        return llm.provider(), llm.model()
    except Exception:
        return "unknown", ""


def write(cfg, m: dict) -> None:
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    (cfg.out_dir / "metrics.json").write_text(json.dumps(m, indent=2), encoding="utf-8")


def one_line(m: dict) -> str:
    bc = m.get("brief_check_pass_rate")
    chk = f"brief check pass {round(100 * bc)}% ({m['briefs_checked']}) / " if bc is not None else ""
    return (f"rows {m['rows_in']} / duplicates {m['duplicates_removed']} / unique {m['unique']} / "
            f"fetch ok {m['fetch_ok']} failed {m['fetch_failed']} / hiring signals {m['hiring_signals']} / "
            f"briefs {m['briefs_written']} / {chk}{m['elapsed_s']}s ({m['seconds_per_account']}s per account) / "
            f"~{m['hours_saved']}h saved vs manual")
