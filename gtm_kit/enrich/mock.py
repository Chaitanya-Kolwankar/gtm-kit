"""Mock provider: a deterministic FAKE contact per domain so the contact flow runs without keys.

Everything it returns is clearly fake: the name carries '(mock)' and the email is on the
reserved .invalid TLD, so it can never reach a real person.
"""
from __future__ import annotations

import zlib

from gtm_kit.enrich.base import Provider

FIRST = ["Alex", "Sam", "Jordan", "Robin", "Casey", "Taylor"]
TITLES = ["Head of Security", "CTO", "Head of IT", "Compliance Lead", "COO", "CISO"]


class MockProvider(Provider):
    name = "mock"

    def enrich(self, account: dict) -> dict:
        h = zlib.crc32(account["domain"].encode())
        first = FIRST[h % len(FIRST)]
        slug = account["domain"].replace(".", "-")
        return {"contact_name": f"{first} Example (mock)",
                "contact_title": TITLES[(h >> 3) % len(TITLES)],
                "contact_email": f"{first.lower()}.mock@{slug}.invalid"}
