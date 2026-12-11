"""Homepage source: fetch the page, parse it, and derive name / industry / country from it.

`fetch` talks to the network (through core.http so tests can stub it). `parse` and `derive` are
pure functions of the HTML and the client config.
"""
from __future__ import annotations

import json
import logging
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from gtm_kit.core import http as web

log = logging.getLogger(__name__)

CCTLD = {"de": "DE", "at": "AT", "ch": "CH", "fr": "FR", "es": "ES", "pl": "PL", "nl": "NL",
         "se": "SE", "it": "IT", "be": "BE", "dk": "DK", "fi": "FI", "no": "NO", "pt": "PT",
         "ie": "IE", "cz": "CZ", "uk": "GB"}
# Order matters: check specific country names before generic ones.
COUNTRY_TEXT = [
    ("AT", ["österreich", "austria", "wien", "vienna", "graz", "linz", "salzburg", "innsbruck"]),
    ("CH", ["schweiz", "switzerland", "suisse", "zürich", "zurich", "basel", "bern", "geneva", "genf"]),
    ("DE", ["deutschland", "germany", "berlin", "münchen", "munich", "hamburg", "köln", "cologne",
            "frankfurt", "stuttgart", "düsseldorf", "leipzig", "dresden", "nürnberg", "karlsruhe"]),
    ("NL", ["netherlands", "nederland", "amsterdam", "rotterdam", "utrecht", "b.v."]),
    ("SE", ["sweden", "sverige", "stockholm", "göteborg", "gothenburg", "malmö"]),
    ("FR", ["france", "paris", "lyon", "marseille", "toulouse", "nantes", "bordeaux"]),
    ("ES", ["españa", "spain", "barcelona", "madrid", "valencia"]),
    ("PL", ["polska", "poland", "kraków", "krakow", "warszawa", "warsaw", "wrocław", "gdańsk"]),
]
LANG_COUNTRY = {"de": "DE", "fr": "FR", "es": "ES", "pl": "PL", "nl": "NL", "sv": "SE"}
COUNTRY_NAMES = {"GERMANY": "DE", "AUSTRIA": "AT", "SWITZERLAND": "CH", "NETHERLANDS": "NL",
                 "SWEDEN": "SE", "FRANCE": "FR", "SPAIN": "ES", "POLAND": "PL", "UK": "GB",
                 "UNITED KINGDOM": "GB", "DENMARK": "DK", "FINLAND": "FI", "NORWAY": "NO",
                 "BELGIUM": "BE", "ITALY": "IT", "PORTUGAL": "PT", "IRELAND": "IE"}
IMPRINT_WORDS = ["impressum", "imprint", "legal-notice", "legal notice", "mentions-legales",
                 "mentions légales", "aviso-legal", "aviso legal", "legal"]


def fetch(domain: str) -> dict:
    """GET https://<domain>. Returns {page, final_url, error}; page is None if unreachable."""
    resp, err = web.fetch(f"https://{domain}")
    if resp is None:
        return {"page": None, "final_url": None, "error": err}
    try:
        page = parse(resp.text, resp.url, domain)
    except Exception as e:  # one bad site must never crash the run
        return {"page": None, "final_url": resp.url, "error": f"parse: {type(e).__name__}"}
    return {"page": page, "final_url": resp.url, "error": err}


def _clean_title(title: str, domain: str = "") -> str:
    """Pick the part of 'Brand | tagline' that looks like the brand."""
    parts = [p.strip() for p in re.split(r"\s+[|\-–—·:]\s+", title.strip()) if p.strip()]
    if not parts:
        return title.strip()
    base = domain.split(".")[0].lower()
    for p in parts:
        if base and base in p.lower().replace(" ", "") and len(p) <= 40:
            return p
    return min(parts, key=len) if len(parts[0]) > 40 else parts[0]


def parse(html: str, final_url: str, domain: str = "") -> dict:
    """Extract name, description, lang, visible text and links from HTML."""
    soup = BeautifulSoup(html, "html.parser")

    def meta(**attrs) -> str:
        tag = soup.find("meta", attrs=attrs)
        return (tag.get("content") or "").strip() if tag else ""

    name = meta(property="og:site_name")
    if not name and soup.title and soup.title.string:
        name = _clean_title(soup.title.string, domain)
    desc = meta(name="description") or meta(property="og:description")
    if not desc:
        for p in soup.find_all("p"):
            t = p.get_text(" ", strip=True)
            if len(t) > 60:
                desc = t
                break
    links = [(urljoin(final_url, a["href"]), a.get_text(" ", strip=True)) for a in soup.find_all("a", href=True)]
    lang = (soup.html.get("lang") if soup.html else "") or ""
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    return {"name": name[:100], "description": desc[:300], "lang": lang.lower()[:2],
            "text": text[:20000], "links": links}


def _text_country(text: str, min_count: int = 1) -> str | None:
    t = text.lower()
    best, best_n = None, min_count - 1
    for code, words in COUNTRY_TEXT:
        n = sum(len(re.findall(rf"(?<![a-zäöüß]){re.escape(w)}(?![a-zäöüß])", t)) for w in words)
        if n > best_n:
            best, best_n = code, n
    return best


def _imprint_country(domain: str, links: list[tuple[str, str]]) -> str | None:
    urls = [h for h, l in links if any(w in (urlparse(h).path + " " + l).lower() for w in IMPRINT_WORDS)
            and domain.split(".")[0] in (urlparse(h).hostname or "")][:2]
    urls += [f"https://{domain}/impressum", f"https://{domain}/imprint"]
    for url in urls[:4]:
        r, _ = web.fetch(url, timeout=8, retries=0)
        if r is not None and r.status_code == 200:
            code = _text_country(BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True))
            if code:
                return code
    return None


def guess_country(domain: str, text: str, lang: str, links=None) -> str | None:
    """Rules: ccTLD, html lang region, imprint page, footer text, then page language."""
    tld = domain.rsplit(".", 1)[-1]
    if tld in CCTLD:
        return CCTLD[tld]
    region = lang[3:5].upper() if len(lang) >= 5 else ""
    if region in CCTLD.values():
        return region
    if lang[:2] in LANG_COUNTRY and lang[:2] != "de":
        return LANG_COUNTRY[lang[:2]]
    code = _imprint_country(domain, links or [])
    if code:
        return code
    code = _text_country(text[-1500:]) or _text_country(text, min_count=2)
    return code or LANG_COUNTRY.get(lang[:2])


def guess_industry(cfg, name: str, desc: str, text: str) -> tuple[str, bool]:
    """Keyword rules from the config. Returns (industry, matched); matched False means the default."""
    default = cfg["default_industry"]["name"]
    head = f" {name} {desc} ".lower()
    body = text[:3000].lower()
    best, best_n, best_head, best_reg = default, 0, 0, False
    for ind, c in cfg["industries"].items():
        n = h = 0
        for k in c["keywords"]:
            pat = rf"\b{re.escape(k)}" + (r"\b" if len(k) <= 3 else "")
            h += len(re.findall(pat, head))
            n += len(re.findall(pat, body))
        n += 5 * h
        if n > best_n:
            best, best_n, best_head, best_reg = ind, n, h, bool(c["regulated"])
    # A regulated industry needs a hit in title/description; body-only hits are ambiguous (-> LLM).
    if best_n >= 5 and (best_head >= 1 or not best_reg) and best != default:
        return best, True
    return default, False


def llm_fallback(cfg, name: str, desc: str, text: str) -> dict | None:
    """One LLM call to fill in industry/country when the rules are unsure. None on any failure."""
    from gtm_kit.core.llm import LLMError, ask
    industries = cfg.industry_names()
    schema = {"type": "object",
              "properties": {"name": {"type": "string"},
                             "industry": {"type": "string", "enum": industries},
                             "country": {"type": "string"}},
              "required": ["name", "industry", "country"]}
    prompt = (f"Classify this {cfg['seller']['target_label']}. industry: one of {', '.join(industries)}. "
              "country: ISO-2 code (e.g. DE, NL, SE) of its headquarters, only if the text below shows it "
              "(address, imprint, language); otherwise 'unknown'. Never guess.\n"
              f"Name: {name}\nDescription: {desc}\nPage text: {text[:1500]}")
    try:
        data = json.loads(ask(prompt, json_schema=schema))
        return data if isinstance(data, dict) else None
    except (LLMError, ValueError) as e:
        log.warning("llm fallback failed: %s", e)
        return None


def derive(cfg, domain: str, page: dict | None, error: str | None, use_llm: bool = True) -> dict:
    """Turn a parsed homepage into account fields (name, description, industry_guess, country_guess)."""
    tld_country = CCTLD.get(domain.rsplit(".", 1)[-1])
    if page is None:
        return {"country_guess": tld_country} if tld_country else {}
    name = page["name"]
    if error or not name or len(name) > 30:
        name = domain.split(".")[0].title()
    industry, matched = guess_industry(cfg, name, page["description"], page["text"])
    country = guess_country(domain, page["text"], page["lang"], page["links"])
    if use_llm and (country is None or not matched):
        from gtm_kit.core import llm
        if not llm.is_mock():  # the mock cannot classify; keep the rule results
            ans = llm_fallback(cfg, name, page["description"], page["text"])
            if ans:
                if not matched and ans.get("industry") in cfg.industry_names():
                    industry = ans["industry"]
                c = str(ans.get("country", "")).strip().upper()
                c = COUNTRY_NAMES.get(c, c)
                if country is None and re.fullmatch(r"[A-Z]{2}", c):
                    country = c
    return {"name": name, "description": page["description"],
            "industry_guess": industry, "country_guess": country}
