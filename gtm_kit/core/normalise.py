"""Domain normalisation and dedupe: the first step of any account table."""
from __future__ import annotations

import re

# Addresses on these domains are people, not companies: inbound triage skips them.
FREE_MAIL = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.de", "outlook.com", "hotmail.com", "live.com",
    "icloud.com", "me.com", "aol.com", "gmx.de", "gmx.net", "gmx.com", "web.de", "t-online.de",
    "proton.me", "protonmail.com", "mail.com", "yandex.com", "zoho.com", "msn.com",
}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalise_domain(raw: str | None) -> str:
    """'https://www.Example.com:443/en/' -> 'example.com'."""
    d = (raw or "").strip().lower()
    d = re.sub(r"^[a-z][a-z0-9+.-]*://", "", d)
    d = d.split("/")[0].split("?")[0].split("#")[0].split(":")[0]
    return d.removeprefix("www.")


def dedupe(raws: list[str]) -> tuple[list[tuple[str, str]], int]:
    """Return ([(domain, raw)] first occurrence wins, count of non-blank rows read)."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    rows_in = 0
    for raw in raws:
        domain = normalise_domain(raw)
        if not domain:
            continue
        rows_in += 1
        if domain not in seen:
            seen.add(domain)
            out.append((domain, (raw or "").strip()))
    return out, rows_in


def valid_email(email: str | None) -> bool:
    return bool(email and _EMAIL_RE.match(email.strip()))


def domain_from_email(email: str) -> str:
    return normalise_domain(email.strip().rsplit("@", 1)[-1])


def is_free_mail(domain: str) -> bool:
    return normalise_domain(domain) in FREE_MAIL
