"""Defaults for the optional `feedback` config section; anything in the config overrides them."""
from __future__ import annotations

DEFAULTS: dict = {
    "min_sample": 5,
    "lift": {"scale": 1.3, "keep": 0.8},
    "clamp": {"min": 0.5, "max": 2.0},
    "benchmarks": {"reply_rate_revise": 0.03, "reply_rate_pause": 0.01,
                   "meeting_to_opportunity_low": 0.40, "meeting_to_opportunity_high": 0.60},
    "banned_words": ["revolutionary", "game-changing", "game changer", "cutting-edge", "world-class",
                     "best-in-class", "state-of-the-art", "seamless", "supercharge", "skyrocket",
                     "unlock", "synergy", "guaranteed", "perfect", "ideal", "innovative"],
    "email_max_words": 180,
    "check_names": True,
    "max_unsupported_claims": 1,
    "allowed_terms": [],
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(base.get(k), dict) and isinstance(v, dict) else v
    return out


def get(cfg) -> dict:
    """The effective feedback settings for a client config."""
    return _merge(DEFAULTS, cfg.get("feedback", {}) or {})
