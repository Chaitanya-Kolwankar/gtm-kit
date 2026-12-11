"""Provider interface for the enrichment waterfall.

A provider takes the account dict and returns a dict of fields it can fill. It never needs to
check which fields are already set: the waterfall only keeps values for fields that are still
empty. Set `needs_key` to the env var that holds its API key; providers without the key are
skipped (never called).
"""
from __future__ import annotations

from gtm_kit.core.config import env


class Provider:
    name = "base"
    needs_key: str | None = None  # env var name, or None when no key is needed

    def __init__(self, cfg=None, use_llm: bool = True):
        self.cfg, self.use_llm = cfg, use_llm

    def available(self) -> bool:
        return not self.needs_key or bool(env(self.needs_key))

    def enrich(self, account: dict) -> dict:  # pragma: no cover - interface
        raise NotImplementedError
