"""Slack sink: "call X today because Y" via an incoming webhook (env SLACK_WEBHOOK_URL).

Dry-run (default) writes the exact payload to out/<client>/payloads/slack.json instead of posting.
`alert_lead` is the same sink used by inbound triage for a single lead.
"""
from __future__ import annotations

import logging

from gtm_kit.core import http as web
from gtm_kit.core.config import env
from gtm_kit.sinks import result, write_payload

log = logging.getLogger(__name__)


def batch_payload(accounts: list[dict], top_n: int) -> dict:
    lines = []
    for i, a in enumerate(accounts[:top_n], 1):
        sig = " [hiring signal]" if a.get("hiring_signal") else ""
        lines.append(f"{i}. *{a.get('name') or a['domain']}* ({a['domain']}) score {a.get('score')}, "
                     f"owner {a.get('owner')}{sig}. Call today because: {a.get('why_now')}")
    return {"text": f"Top {len(lines)} accounts to call today:\n" + "\n".join(lines)}


def lead_payload(lead: dict) -> dict:
    who = lead.get("name") or lead.get("email")
    return {"text": f":zap: New inbound lead: {who} at *{lead['domain']}* -> {lead['owner']}. "
                    f"Score {lead['score']}. Call because: {lead['why_now']}"}


def _post(payload: dict) -> tuple[bool, str]:
    url = env("SLACK_WEBHOOK_URL")
    if not url:
        return False, "SLACK_WEBHOOK_URL not set"
    r, err = web.request("POST", url, json=payload, timeout=10)
    return (err is None), (err or "posted")


def run(cfg, accounts: list[dict], dry_run: bool) -> dict:
    payload = batch_payload(accounts, int(cfg.sink("slack").get("top_n", 5)))
    if dry_run:
        return result("slack", "dry-run", True, "payload written, nothing posted", write_payload(cfg, "slack", payload))
    ok, detail = _post(payload)
    return result("slack", "live" if ok else "skipped", ok, detail)


def alert_lead(cfg, lead: dict, dry_run: bool) -> dict:
    """Alert for one inbound lead. Returns a sink result; never raises."""
    if not cfg.sink_enabled("slack"):
        return result("slack", "skipped", False, "slack sink not enabled")
    payload = lead_payload(lead)
    try:
        if dry_run:
            return result("slack", "dry-run", True, "payload written, nothing posted",
                          write_payload(cfg, "slack_inbound", payload))
        ok, detail = _post(payload)
        return result("slack", "live" if ok else "skipped", ok, detail)
    except Exception as e:
        log.warning("slack alert failed: %s", e)
        return result("slack", "skipped", False, f"{type(e).__name__}: {e}")
