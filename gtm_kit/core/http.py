"""HTTP helper: one session, a real User-Agent, a timeout on everything, one retry with backoff.

Other modules call `web.fetch(...)` through the module (not `from ... import fetch`) so tests can
monkeypatch it and run fully offline. Nothing here raises: callers get (response, error).
"""
from __future__ import annotations

import logging
import time

import requests

log = logging.getLogger(__name__)
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en;q=0.9,de;q=0.8",
}
PAUSE_S = 1.0     # polite pause between accounts
BACKOFF_S = 2.0   # wait before the single retry
_session: requests.Session | None = None


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(HEADERS)
    return _session


def request(method: str, url: str, *, timeout: float = 15, retries: int = 1, json=None,
            headers: dict | None = None, params: dict | None = None):
    """Send a request; retry once on network error, 5xx or 429. Returns (response|None, error|None)."""
    err = None
    for attempt in range(retries + 1):
        try:
            r = session().request(method, url, timeout=timeout, allow_redirects=True,
                                  json=json, headers=headers, params=params)
            if (r.status_code >= 500 or r.status_code == 429) and attempt < retries:
                err = f"HTTP {r.status_code}"
                time.sleep(BACKOFF_S)
                continue
            if r.status_code >= 400:
                return r, f"HTTP {r.status_code}"
            return r, None
        except requests.RequestException as e:
            err = f"{type(e).__name__}: {str(e)[:100]}"
            if attempt < retries:
                time.sleep(BACKOFF_S)
    return None, err


def fetch(url: str, timeout: float = 15, retries: int = 1):
    """GET a page. Returns (response|None, error|None); a 4xx still returns the response."""
    return request("GET", url, timeout=timeout, retries=retries)


def pause() -> None:
    if PAUSE_S > 0:
        time.sleep(PAUSE_S)
