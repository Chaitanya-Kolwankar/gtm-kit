"""Apollo.io provider (STUB: runs only when APOLLO_API_KEY is set; never called without it).

Intended call shape (People API Search): POST https://api.apollo.io/api/v1/mixed_people/api_search
with header x-api-key: <key> and JSON {"q_organization_domains_list": [<domain>], "person_titles": [...],
"per_page": 5}. Response: {"people": [{"first_name", "last_name", "title", "email"}]}.
TODO: untested against the live API, and Apollo may return no email in search results (a separate
enrichment/match call that spends credits is then needed). Verify before relying on it.
"""
from __future__ import annotations

import logging

from gtm_kit.core import http as web
from gtm_kit.core.config import env
from gtm_kit.enrich.base import Provider
from gtm_kit.enrich.hunter import DEFAULT_TITLE_WORDS, pick_contact

log = logging.getLogger(__name__)


class ApolloProvider(Provider):
    name = "apollo"
    needs_key = "APOLLO_API_KEY"

    def enrich(self, account: dict) -> dict:
        words = (self.cfg.get("enrichment.title_keywords") if self.cfg else None) or DEFAULT_TITLE_WORDS
        body = {"q_organization_domains_list": [account["domain"]], "person_titles": words, "per_page": 5}
        r, err = web.request("POST", "https://api.apollo.io/api/v1/mixed_people/api_search", timeout=20,
                             json=body, headers={"x-api-key": env(self.needs_key)})
        if r is None or err:
            log.warning("apollo %s: %s", account["domain"], err)
            return {}
        people = [{"email": p.get("email"), "title": p.get("title"),
                   "name": f"{p.get('first_name') or ''} {p.get('last_name') or ''}".strip()}
                  for p in (r.json().get("people") or [])]
        best = pick_contact(people, words)
        if not best:
            return {}
        return {"contact_name": best["name"] or None, "contact_title": best["title"], "contact_email": best["email"]}
