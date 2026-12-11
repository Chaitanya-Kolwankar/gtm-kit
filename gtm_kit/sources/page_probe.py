"""Page probe: is there a public page (trust center, API docs, pricing...) whose absence is a signal?

Configured by `page_probe` in the client config: link keywords (URL slugs that count as the page),
subdomains and paths to probe directly. A wildcard-subdomain check avoids false positives.
"""
from __future__ import annotations

import logging
import re
import uuid
from urllib.parse import urlparse

from gtm_kit.core import http as web

log = logging.getLogger(__name__)
LANG_PREFIX = re.compile(r"^[a-z]{2}(-[a-z]{2})?$")


def _is_page_link(href: str, domain: str, slugs) -> bool:
    """True for a same-site link whose URL path is a short page with one of the slugs."""
    u = urlparse(href.lower())
    if domain.split(".")[0] not in (u.hostname or ""):
        return False
    segs = [x for x in u.path.split("/") if x]
    if segs and LANG_PREFIX.match(segs[0]):
        segs = segs[1:]
    return bool(segs) and len(segs) <= 2 and segs[-1] in slugs


def probe(cfg, domain: str, links: list[tuple[str, str]]) -> dict:
    """Return {has_page: 0|1, page_url}. Never raises."""
    try:
        return _probe(cfg, domain, links)
    except Exception as e:
        log.warning("%s: page probe failed: %s", domain, e)
        return {"has_page": 0, "page_url": None}


def _probe(cfg, domain: str, links) -> dict:
    conf = cfg["page_probe"]
    slugs = {k.lower() for k in conf["link_keywords"]}
    base = domain.split(".")[0]
    # A wildcard DNS/redirect answers for ANY subdomain: probe a random one first and ignore
    # a sub.<domain> probe that lands on the same host.
    junk, _ = web.fetch(f"https://zz{uuid.uuid4().hex[:10]}.{domain}", timeout=8, retries=0)
    junk_host = (urlparse(junk.url).hostname or "") if junk is not None and junk.status_code < 500 else None
    for sub in conf["subdomains"]:
        r, _ = web.fetch(f"https://{sub}.{domain}", timeout=8, retries=0)
        if r is None:
            continue
        host = urlparse(r.url).hostname or ""
        if host == junk_host:
            log.info("%s: %s. is a wildcard subdomain, ignored", domain, sub)
            continue
        if host.startswith(f"{sub}.") and base in host and r.status_code in (200, 401, 403):
            return {"has_page": 1, "page_url": r.url}
    for href, _text in links:
        if href.startswith("http") and _is_page_link(href, domain, slugs):
            return {"has_page": 1, "page_url": href}
    for path in (p.strip("/") for p in conf["paths"]):
        r, _ = web.fetch(f"https://{domain}/{path}", timeout=8, retries=0)
        if r is not None and r.status_code == 200 and base in (urlparse(r.url).hostname or "") \
                and urlparse(r.url).path.strip("/").split("/")[-1] in slugs:
            return {"has_page": 1, "page_url": r.url}
    return {"has_page": 0, "page_url": None}
