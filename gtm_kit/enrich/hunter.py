"""Hunter.io provider (STUB: runs only when HUNTER_API_KEY is set; never called without it).

Real call shape (Domain Search): GET https://api.hunter.io/v2/domain-search?domain=<d>&limit=10&api_key=<key>
Response: {"data": {"emails": [{"value", "first_name", "last_name", "position", "confidence"}]}}
TODO: untested against the live API (no key was available when this was written). Check the
quota/credit cost on your plan before enabling it on a long list.
"""
from __future__ import annotations

import logging

from gtm_kit.core import http as web
from gtm_kit.core.config import env
from gtm_kit.enrich.base import Provider

log = logging.getLogger(__name__)
DEFAULT_TITLE_WORDS = ["security", "ciso", "cto", "it", "compliance", "head", "chief", "coo"]


def pick_contact(people: list[dict], title_words: list[str]) -> dict | None:
    """Pick the person whose title matches the most configured words; first with an email otherwise."""
    people = [p for p in people if p.get("email")]
    if not people:
        return None
    return max(people, key=lambda p: sum(w in (p.get("title") or "").lower() for w in title_words))


class HunterProvider(Provider):
    name = "hunter"
    needs_key = "HUNTER_API_KEY"

    def enrich(self, account: dict) -> dict:
        r, err = web.request("GET", "https://api.hunter.io/v2/domain-search", timeout=15,
                             params={"domain": account["domain"], "limit": 10, "api_key": env(self.needs_key)})
        if r is None or err:
            log.warning("hunter %s: %s", account["domain"], err)
            return {}
        emails = (r.json().get("data") or {}).get("emails") or []
        people = [{"email": e.get("value"), "title": e.get("position"),
                   "name": f"{e.get('first_name') or ''} {e.get('last_name') or ''}".strip()} for e in emails]
        words = (self.cfg.get("enrichment.title_keywords") if self.cfg else None) or DEFAULT_TITLE_WORDS
        best = pick_contact(people, words)
        if not best:
            return {}
        return {"contact_name": best["name"] or None, "contact_title": best["title"], "contact_email": best["email"]}
