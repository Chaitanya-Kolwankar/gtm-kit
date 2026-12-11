"""Enrichment waterfall: run providers in the configured order, fill only what is still missing.

Records which provider filled which field, so metrics can report coverage per field and per
provider (the "65% to 91%" style numbers). Providers without their API key are skipped, and a
provider that raises is logged and skipped: one bad API never stops the run.
"""
from __future__ import annotations

import logging

from gtm_kit.enrich.apollo import ApolloProvider
from gtm_kit.enrich.homepage import HomepageProvider
from gtm_kit.enrich.hunter import HunterProvider
from gtm_kit.enrich.mock import MockProvider

log = logging.getLogger(__name__)
REGISTRY = {"homepage": HomepageProvider, "mock": MockProvider, "hunter": HunterProvider, "apollo": ApolloProvider}
DEFAULT_FIELDS = ["name", "description", "industry_guess", "country_guess",
                  "contact_name", "contact_title", "contact_email"]


def fields(cfg) -> list[str]:
    return cfg.get("enrichment.fields") or DEFAULT_FIELDS


def build(cfg, use_llm: bool = True) -> list:
    return [REGISTRY[n](cfg, use_llm) for n in cfg["enrichment"]["providers"]]


def run(cfg, account: dict, providers: list) -> dict:
    """Enrich `account` in place. Returns a trace: {filled: {field: provider}, skipped, errors}."""
    wanted = fields(cfg)
    trace: dict = {"filled": {}, "skipped": {}, "errors": {}}

    def missing() -> list[str]:
        return [f for f in wanted if not account.get(f)]

    for p in providers:
        if not missing():
            break
        if not p.available():
            trace["skipped"][p.name] = f"{p.needs_key} not set"
            continue
        try:
            got = p.enrich(account) or {}
        except Exception as e:
            log.warning("%s: provider %s failed: %s", account.get("domain"), p.name, e)
            trace["errors"][p.name] = f"{type(e).__name__}: {str(e)[:80]}"
            continue
        for f, v in got.items():
            if f in wanted and v and not account.get(f):
                account[f] = v
                trace["filled"][f] = p.name
            elif f not in wanted and v and not account.get(f):  # extra fields are kept, not counted
                account[f] = v
    return trace
