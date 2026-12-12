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


# ---- rule ids: let the feedback loop map stored reason strings back to rules and weights ----

def catalog(cfg) -> list[dict]:
    """Every scoring rule as {id, label, needle, path, weight}.

    `needle` is the text that starts the rule's reason in `score_reasons`; `path` is the dotted
    config key that holds its weight (used to write suggested weights). Keep in step with
    `score_account` when you add a rule.
    """
    out = []
    for name, c in cfg["industries"].items():
        out.append({"id": f"industry:{name}", "label": f"industry: {name}", "needle": c["reason"],
                    "path": f"industries.{name}.points", "weight": c["points"]})
    d = cfg["default_industry"]
    out.append({"id": f"industry:{d['name']}", "label": f"industry: {d['name']} (default)",
                "needle": d["reason"], "path": "default_industry.points", "weight": d["points"]})
    p, g, sc = cfg["page_probe"], cfg["geo"], cfg["scoring"]
    out += [
        {"id": "page_missing", "label": f"no {p['short_label']}", "needle": p["reason_if_missing"],
         "path": "page_probe.points_if_missing", "weight": p["points_if_missing"]},
        {"id": "geo_core", "label": f"core market ({g['core_label']})", "needle": g["core_reason"],
         "path": "geo.core_points", "weight": g["core_points"]},
        {"id": "geo_other", "label": "other market", "needle": g["other_reason"].split("{country}")[0],
         "path": "geo.other_points", "weight": g["other_points"]},
        {"id": "fetch_error", "label": "homepage blocked", "needle": sc["fetch_error_reason"],
         "path": "scoring.fetch_error_points", "weight": sc["fetch_error_points"]},
        {"id": "hiring_signal", "label": "hiring signal", "needle": sc["hiring_signal_reason"],
         "path": "scoring.hiring_signal_points", "weight": sc["hiring_signal_points"]},
    ]
    return out


def reason_ids(cfg, score_reasons: str | None) -> list[str]:
    """Rule ids that fired, read from the stored `score_reasons` text. Unknown text is ignored.

    Substring match on the rule's reason (not a split on ';'), so a ';' inside a signal text
    cannot break the parsing.
    """
    text = score_reasons or ""
    ids = []
    for r in catalog(cfg):
        n = r["needle"]
        if n and (f"{n} (" in text or f"{n}: " in text or (r["id"] == "geo_other" and n in text)):
            if r["id"] not in ids:
                ids.append(r["id"])
    return ids
