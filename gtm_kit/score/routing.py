"""Owner assignment from the config: a country map, or a stable round-robin.

country_map: routing.country_map {"DE": "Rep A", "*": "Rep B"}; "*" is the catch-all for any
known country not listed. Unknown country -> routing.fallback_owner (default "Unassigned").
round_robin: routing.owners [..]; the owner is picked by a hash of the domain, so a re-run gives
the same owner (idempotent) and the load spreads evenly.
"""
from __future__ import annotations

import zlib


def assign(cfg, acct: dict) -> str:
    r = cfg["routing"]
    fallback = r.get("fallback_owner", "Unassigned")
    if r["mode"] == "round_robin":
        owners = r["owners"]
        return owners[zlib.crc32(acct["domain"].encode()) % len(owners)]
    country = (acct.get("country_guess") or "").upper()
    if not country:
        return fallback
    cmap = r["country_map"]
    return cmap.get(country) or cmap.get("*") or fallback
