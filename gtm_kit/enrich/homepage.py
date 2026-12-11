"""Built-in provider: fields derived from the homepage the sources stage already fetched."""
from __future__ import annotations

from gtm_kit.enrich.base import Provider
from gtm_kit.sources import homepage


class HomepageProvider(Provider):
    name = "homepage"

    def enrich(self, account: dict) -> dict:
        return homepage.derive(self.cfg, account["domain"], account.get("_page"),
                               account.get("fetch_error"), self.use_llm)
