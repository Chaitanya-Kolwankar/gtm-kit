"""Sinks: where results go (CSV files, Slack, CRM). Each is optional and enabled in config.

Every sink exposes run(cfg, accounts, dry_run) -> result dict:
    {"sink", "mode": "file"|"dry-run"|"live"|"skipped", "ok", "detail", "payload"}
File sinks always write their CSV. Network sinks (slack, crm_hubspot) only POST when dry_run is
False; in dry-run they write the exact payload to out/<client>/payloads/<sink>.json and log it.
`accounts` is the ranked list of account dicts for this run.
"""
from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)
ORDER = ["call_list_csv", "clay_csv", "sequencer_csv", "slack", "crm_hubspot"]


def write_payload(cfg, name: str, payload) -> str:
    """Write a payload JSON under out/<client>/payloads/ and return its path relative to out/<client>."""
    d = cfg.payload_dir
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{name}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log.info("payload written: %s", path)
    return f"payloads/{name}.json"


def write_csv(path: Path, columns: list[str], rows: list[list]) -> int:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columns)
        w.writerows(rows)
    return len(rows)


def result(sink: str, mode: str, ok: bool, detail: str, payload: str | None = None) -> dict:
    return {"sink": sink, "mode": mode, "ok": ok, "detail": detail, "payload": payload}


def run_all(cfg, accounts: list[dict], dry_run: bool) -> list[dict]:
    """Run every enabled sink; a failing sink is logged and reported, never fatal."""
    from gtm_kit.sinks import call_list_csv, clay_csv, crm_hubspot, sequencer_csv, slack
    mods = {"call_list_csv": call_list_csv, "clay_csv": clay_csv, "sequencer_csv": sequencer_csv,
            "slack": slack, "crm_hubspot": crm_hubspot}
    out = []
    for name in ORDER:
        if not cfg.sink_enabled(name):
            continue
        try:
            res = mods[name].run(cfg, accounts, dry_run)
        except Exception as e:
            log.exception("SINK FAILED: %s", name)
            res = result(name, "skipped", False, f"{type(e).__name__}: {e}")
        log.info("sink %s: %s ok=%s %s", name, res["mode"], res["ok"], res["detail"])
        out.append(res)
    return out
