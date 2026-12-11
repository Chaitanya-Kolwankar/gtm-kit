"""HubSpot sink: write score, why_now and brief_url onto company records.

Auth: a private-app token in env HUBSPOT_TOKEN with scopes crm.objects.companies.read and
crm.objects.companies.write. Per account: search companies by domain, then PATCH the match or
POST a new company. (HubSpot's batch upsert cannot use `domain` as the idProperty, only a custom
unique property, so search-then-update is the simple route; for large lists create a unique
property and use /crm/v3/objects/companies/batch/upsert.)

The three target property names are configurable (`sinks.crm_hubspot.properties`) and must exist
in HubSpot first (single-line text or number). Default is dry-run: the payload is written to
out/<client>/payloads/crm_hubspot.json and nothing is sent. TODO: live path is untested against a
real portal; try it on a sandbox account first.
"""
from __future__ import annotations

import logging

from gtm_kit.core import http as web
from gtm_kit.core.config import env
from gtm_kit.sinks import result, write_payload

log = logging.getLogger(__name__)
BASE = "https://api.hubapi.com"


def build_ops(cfg, accounts: list[dict]) -> list[dict]:
    conf = cfg.sink("crm_hubspot")
    props = conf.get("properties") or {"score": "gtm_score", "why_now": "gtm_why_now", "brief_url": "gtm_brief_url"}
    base_url = conf.get("brief_base_url", "").rstrip("/")
    ops = []
    for a in accounts[: int(conf.get("max_accounts", 25))]:
        brief_url = f"{base_url}/{a['brief_path']}" if base_url and a.get("brief_path") else (a.get("brief_path") or "")
        values = {"score": a.get("score"), "why_now": a.get("why_now"), "brief_url": brief_url}
        ops.append({
            "domain": a["domain"],
            "search": {"filterGroups": [{"filters": [{"propertyName": "domain", "operator": "EQ", "value": a["domain"]}]}],
                       "limit": 1},
            "properties": {props[k]: v for k, v in values.items() if k in props and v not in (None, "")},
            "create_extra": {"domain": a["domain"], "name": a.get("name") or a["domain"]},
        })
    return ops


def _live(ops: list[dict]) -> tuple[int, int, list[str]]:
    headers = {"Authorization": f"Bearer {env('HUBSPOT_TOKEN')}"}
    done, failed, errs = 0, 0, []
    for op in ops:
        r, err = web.request("POST", f"{BASE}/crm/v3/objects/companies/search", json=op["search"], headers=headers)
        if r is None or err:
            failed += 1
            errs.append(f"{op['domain']}: search {err}")
            continue
        found = r.json().get("results") or []
        if found:
            r2, err2 = web.request("PATCH", f"{BASE}/crm/v3/objects/companies/{found[0]['id']}",
                                   json={"properties": op["properties"]}, headers=headers)
        else:
            r2, err2 = web.request("POST", f"{BASE}/crm/v3/objects/companies",
                                   json={"properties": {**op["create_extra"], **op["properties"]}}, headers=headers)
        if r2 is None or err2:
            failed += 1
            errs.append(f"{op['domain']}: write {err2}")
        else:
            done += 1
    return done, failed, errs


def run(cfg, accounts: list[dict], dry_run: bool) -> dict:
    ops = build_ops(cfg, accounts)
    if dry_run:
        return result("crm_hubspot", "dry-run", True, f"{len(ops)} company upserts planned, nothing sent",
                      write_payload(cfg, "crm_hubspot", {"operations": ops}))
    if not env("HUBSPOT_TOKEN"):
        return result("crm_hubspot", "skipped", False, "HUBSPOT_TOKEN not set")
    done, failed, errs = _live(ops)
    for e in errs:
        log.warning("hubspot: %s", e)
    return result("crm_hubspot", "live", failed == 0, f"{done} upserted, {failed} failed")
