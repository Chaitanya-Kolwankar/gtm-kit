"""Inbound triage (speed to lead): one lead in, a scored and routed alert out.

lead = {"email", "name", "company_domain"?, "message"?}. Steps: pick the company domain, skip
free-mail senders (a gmail address says nothing about the company), then run the SAME enrich,
score and route code as the batch pipeline, upsert the account (source=inbound), send the Slack
alert and report time_to_alert_ms. Never raises: bad input returns a skipped result with a reason.
"""
from __future__ import annotations

import logging
import time

from gtm_kit.core import db
from gtm_kit.core.config import Config, load_client
from gtm_kit.core.normalise import domain_from_email, is_free_mail, normalise_domain, valid_email
from gtm_kit.pipeline import process_account, score_and_route
from gtm_kit.sinks import slack

log = logging.getLogger("triage")


def _skip(reason: str, t0: float, domain: str | None = None) -> dict:
    log.info("lead skipped: %s", reason)
    return {"domain": domain, "skipped": True, "reason": reason, "skipped_reason": reason, "score": None, "owner": None,
            "why_now": None, "alerted": False, "time_to_alert_ms": None}


def process_lead(client: str | Config, lead: dict, dry_run: bool = True, use_llm: bool = True,
                 root=None, data_root=None) -> dict:
    t0 = time.monotonic()
    try:
        cfg = client if isinstance(client, Config) else load_client(client, root=root, data_root=data_root)
        email = (lead.get("email") or "").strip()
        if not valid_email(email):
            return _skip("missing or invalid email", t0)
        domain = normalise_domain(lead.get("company_domain") or "") or domain_from_email(email)
        if is_free_mail(domain):
            return _skip(f"free-mail domain {domain}: no company to score (send company_domain to override)",
                         t0, domain)
        preset = {k: v for k, v in {"contact_name": lead.get("name"), "contact_email": email}.items() if v}
        acct, trace = process_account(cfg, domain, domain, use_llm, "inbound", preset=preset)
        fields, _ = score_and_route(cfg, acct, use_llm)
        acct.update(fields)
        conn = db.connect(cfg.db_path)
        try:
            db.upsert(conn, domain, acct)
        finally:
            conn.close()
        res = {"domain": domain, "score": acct["score"], "owner": acct["owner"], "why_now": acct["why_now"],
               "name": lead.get("name"), "email": email}
        alert = slack.alert_lead(cfg, {**res, "name": lead.get("name"), "email": email}, dry_run)
        res.update({"alerted": bool(alert["ok"]), "alert_mode": alert["mode"], "alert_detail": alert["detail"],
                    "alert_payload": alert["payload"], "hiring_signal": acct.get("hiring_signal"),
                    "reasons": acct["score_reasons"], "skipped": False, "skipped_reason": "",
                    "time_to_alert_ms": int((time.monotonic() - t0) * 1000)})
        log.info("lead %s -> %s score=%s owner=%s alerted=%s in %sms", email, domain, res["score"],
                 res["owner"], res["alerted"], res["time_to_alert_ms"])
        return res
    except Exception as e:
        log.exception("LEAD FAILED")
        return {**_skip(f"error: {type(e).__name__}: {e}", t0), "error": True}
