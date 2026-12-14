"""Careers signal: does the company hire for roles that show it needs what the client sells?

Find the careers page (a homepage link containing career/jobs/karriere, else /careers, then /jobs),
search it for configured keywords (e.g. "ISO 27001", "CISO") and return hiring_signal 0/1 plus
signal_text. A missing or blocked page gives hiring_signal 0 and a reason. Never raises.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from gtm_kit.core import http as web

log = logging.getLogger(__name__)


DEFAULT_EXCLUDE = ["labor law", "labour law", "tax compliance", "legal"]


def _hit(text: str, kw: str, exclude: list[str]):
    """Yield True for each whole-phrase match of kw not sitting next to an excluded phrase (e.g. 'Labor Law')."""
    for m in re.finditer(rf"(?<!\w){re.escape(kw)}(?!\w)", text, re.I):
        window = text[max(0, m.start() - 40):m.end() + 40].lower()
        if not any(e in window for e in exclude):
            yield True


def _candidates(cfg, domain: str, links: list[tuple[str, str]]) -> list[str]:
    conf = cfg["careers"]
    kws = [k.lower() for k in conf["link_keywords"]]
    base = domain.split(".")[0]
    out: list[str] = []
    for href, text in links:
        u = urlparse(href)
        if not href.startswith("http") or base not in (u.hostname or ""):
            continue
        if any(k in (u.path + " " + text).lower() for k in kws) and href not in out:
            out.append(href)
    for p in conf["fallback_paths"]:
        url = f"https://{domain}/{p.strip('/')}"
        if url not in out:
            out.append(url)
    return out[:4]


def _match(cfg, html: str) -> str | None:
    """First configured keyword found; returns 'keyword (in: nearby job title)'."""
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text = soup.get_text(" ", strip=True)
    exclude = [e.lower() for e in cfg.get("careers.exclude", DEFAULT_EXCLUDE)]
    for kw in cfg["careers"]["keywords"]:
        if any(_hit(text, kw, exclude)):
            title = ""
            for el in soup.find_all(["h1", "h2", "h3", "h4", "a", "li"]):
                s = el.get_text(" ", strip=True)
                if re.search(re.escape(kw), s, re.I) and len(s) <= 120:
                    title = s
                    break
            return f"{kw} (in: {title})" if title else kw
    return None


def check(cfg, domain: str, links: list[tuple[str, str]] | None = None) -> dict:
    """Return {careers_url, hiring_signal, signal_text, signal_checked_at}."""
    out = {"careers_url": None, "hiring_signal": 0, "signal_text": None,
           "signal_checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        reasons = []
        for url in _candidates(cfg, domain, links or []):
            r, err = web.fetch(url, timeout=10, retries=0)
            if r is None or r.status_code != 200:
                reasons.append(err or f"HTTP {getattr(r, 'status_code', '?')}")
                continue
            out["careers_url"] = r.url
            hit = _match(cfg, r.text)
            if hit:
                out["hiring_signal"], out["signal_text"] = 1, hit
            else:
                out["signal_text"] = "careers page found, no matching role"
            return out
        out["signal_text"] = "no careers page found" + (f" ({reasons[0]})" if reasons else "")
        log.info("%s: %s", domain, out["signal_text"])
    except Exception as e:
        log.warning("%s: careers check failed: %s", domain, e)
        out["signal_text"] = f"careers check failed: {type(e).__name__}"
    return out
