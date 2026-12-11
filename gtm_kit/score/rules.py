"""Explainable rule scoring. Every point comes with a reason string; weights live in the config.

Rules: industry (or default industry), public page missing, geography (core vs other market),
hiring signal, homepage fetch error. Add a rule by appending an `add(...)` call below and a key
under `scoring` in the config.
"""
from __future__ import annotations


def score_account(cfg, acct: dict) -> tuple[int, list[str]]:
    """Return (score, reasons), reasons sorted strongest first."""
    score, items = 0, []

    def add(points, text):
        nonlocal score
        score += points
        items.append((points, f"{text} ({cfg.signed(points)})"))

    ind = cfg["industries"].get(acct.get("industry_guess") or "")
    if ind:
        add(ind["points"], ind["reason"])
    else:
        add(cfg["default_industry"]["points"], cfg["default_industry"]["reason"])
    probe = cfg["page_probe"]
    if not acct.get("has_page"):
        add(probe["points_if_missing"], probe["reason_if_missing"])
    geo, country = cfg["geo"], acct.get("country_guess")
    if country in geo["core_countries"]:
        add(geo["core_points"], geo["core_reason"])
    elif country:
        add(geo["other_points"], geo["other_reason"].format(country=country))
    sc = cfg["scoring"]
    if acct.get("fetch_error"):
        add(sc["fetch_error_points"], sc["fetch_error_reason"])
    if acct.get("hiring_signal"):
        reason = sc["hiring_signal_reason"]
        if acct.get("signal_text"):
            reason += f": {acct['signal_text']}"
        add(sc["hiring_signal_points"], reason)
    items.sort(key=lambda x: -abs(x[0]))  # stable: ties keep rule order
    return score, [t for _, t in items]
