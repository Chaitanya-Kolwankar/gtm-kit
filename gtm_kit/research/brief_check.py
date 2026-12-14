"""AI output governance: check that a written brief only states facts that are in its source.

Layer (a), deterministic, always runs: banned hype words, every number and every capitalised name /
acronym in the brief must appear in the source text (or be an allowed offer item / seller term),
first-email length limit, the sign-off placeholder (e.g. "[AE name]") is present.
Layer (b), optional LLM: lists the brief's factual claims and whether the source supports each.
Skipped with --no-llm and with the mock provider (which cannot judge).

The source is what the brief prompt was built from: the stored homepage text plus the account's own
fields (name, description, signal, score reasons). Failed briefs are marked "needs review"; the run
is never blocked. Results are stored on the account (brief_check_status / brief_check_issues).
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from gtm_kit.feedback import settings

log = logging.getLogger(__name__)
# Mid-sentence capitalised words that are not facts about the company.
COMMON = {"I", "We", "Our", "Your", "You", "The", "EU", "DACH", "English", "Hi", "Best", "Regards", "Thanks",
          "AE", "LLM", "CTO", "CEO", "CISO", "IT", "API", "SaaS", "B2B", "AI"}
# Ordinary capitalised words that are never a made-up company or person name.
STOPLIST = set("""
Germany German Austria Austrian Switzerland Swiss France French Spain Spanish Italy Italian Netherlands Dutch
Belgium Belgian Denmark Danish Sweden Swedish Norway Norwegian Finland Finnish Poland Polish Portugal Portuguese
Ireland Irish Britain British England UK USA US Czech Hungary Estonia Latvia Lithuania Luxembourg Europe European
Europeans Nordics Nordic Baltic Benelux DACH EU EMEA EEA APAC Berlin Munich Hamburg Vienna Zurich Paris London
Amsterdam Stockholm
OEM OEMs Tier Tiers SaaS PaaS B2B B2C SME SMB SMBs ERP CRM API APIs AI ML IT HR KPI ROI SLA SSO MFA VPN
CEO CTO CISO CFO COO CIO CPO DPO AE BDR SDR Account Executive Manager Director Head Lead Officer Engineer
Engineering Product Security Compliance Finance Sales Marketing Operations Founder CoFounder President VP Chief
Team Teams Customer Customers Partner Partners Company Companies Business Market Platform Software Solution
Solutions Service Services Industry Group Regulation Regulations Directive Act Law Standard Standards Framework
Frameworks Certification Certifications Audit Audits Risk Data Cloud Cyber Digital Supplier Suppliers Vendor Vendors
ISO SOC NIS2 DORA TISAX GDPR HIPAA PCI DSS AIC NIS CRA
Monday Tuesday Wednesday Thursday Friday Saturday Sunday
January February March April May June July August September October November December
Hi Hello Dear Best Regards Thanks Cheers Kind Sincerely English Mr Ms Mrs Dr
Q1 Q2 Q3 Q4 H1 H2 EUR USD GBP CHF
""".split())
NUM_RE = re.compile(r"\d[\d.,]*\d|\d")
NAME_RE = re.compile(r"\b[A-Z][A-Za-z0-9&]{2,}(?:\s+[A-Z][A-Za-z0-9&]{2,})*\b|\b[A-Z]{2,}\b")


def source_corpus(a: dict) -> str:
    """Everything the brief prompt was allowed to use, lowercased, for substring checks."""
    parts = [a.get("source_text"), a.get("name"), a.get("description"), a.get("domain"),
             a.get("industry_guess"), a.get("country_guess"), a.get("signal_text"), a.get("score_reasons"),
             a.get("why_now"), str(a.get("score") if a.get("score") is not None else "")]
    return " ".join(str(p) for p in parts if p).lower()


def load_brief(cfg, a: dict) -> dict | None:
    """Read the sections of a written brief back from its Markdown file. None if unreadable."""
    p = a.get("brief_path")
    if not p:
        return None
    try:
        md = (cfg.out_dir / p).read_text(encoding="utf-8")
    except OSError:
        return None

    def section(title: str) -> str:
        m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |^---$|\Z)", md, re.M | re.S)
        return m.group(1).strip() if m else ""

    tp = [re.sub(r"^\d+\.\s*", "", ln).strip() for ln in section("Talking points").splitlines() if ln.strip()]
    return {"reasoning": section("Reasoning"), "talking_points": tp, "proposal_draft": section("Proposal draft")}


def _allowed(cfg, a: dict, fb: dict) -> set[str]:
    words = set(COMMON) | STOPLIST | set(fb["allowed_terms"]) | set(cfg["brief"]["offer_items"])
    for item in [*cfg["brief"]["offer_items"], *fb["allowed_terms"], *(cfg.get("industries", {}) or {})]:
        words |= set(re.findall(r"[A-Za-z0-9&]+", str(item)))
    words |= set((cfg.get("routing", {}) or {}).get("country_map", {}) or {})
    for src in (cfg["seller"]["name"], cfg["seller"]["signoff"], cfg["seller"].get("target_label", ""),
                a.get("name") or "", a["domain"]):
        words |= set(re.findall(r"[A-Za-z0-9&]+", src))
    return {w.lower() for w in words}


def _strip_allowed(text: str, cfg) -> str:
    text = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", text)  # placeholders like [AE name], {first name}
    for item in sorted(cfg["brief"]["offer_items"], key=len, reverse=True):
        text = re.sub(re.escape(item), " ", text, flags=re.I)
    return text


def deterministic(cfg, a: dict, brief: dict) -> list[str]:
    """Layer (a): return a list of problems (empty means clean)."""
    fb = settings.get(cfg)
    body = "\n".join([brief["reasoning"], *brief["talking_points"], brief["proposal_draft"]])
    low, corpus = body.lower(), source_corpus(a)
    problems = []
    for w in fb["banned_words"]:
        if re.search(rf"(?<![a-z]){re.escape(w.lower())}(?![a-z])", low):
            problems.append(f"banned word: {w}")
    seen: set[str] = set()
    for n in NUM_RE.findall(_strip_allowed(body, cfg)):
        n = n.strip(".,")
        if n and n not in seen and not re.search(rf"(?<!\d){re.escape(n)}(?!\d)", corpus):
            problems.append(f"number not in source: {n}")
        seen.add(n)
    if fb["check_names"]:
        allowed = _allowed(cfg, a, fb)
        flagged: set[str] = set()
        for sent in re.split(r"(?<=[.!?])\s+|\n+", _strip_allowed(body, cfg)):
            words = sent.strip().split(None, 1)
            rest = words[1] if len(words) > 1 else ""  # first word of a sentence is capitalised anyway
            for m in NAME_RE.findall(rest):
                # judge each token: stoplisted / allowed / present in the source text are fine
                left = [p for p in m.split() if p.lower() not in allowed and p.lower() not in corpus]
                name = " ".join(left)
                if not name or name.lower() in flagged:
                    continue
                flagged.add(name.lower())
                problems.append(f"name not in source: {name}")
    n_words = len(brief["proposal_draft"].split())
    if n_words > fb["email_max_words"]:
        problems.append(f"email too long: {n_words} words (limit {fb['email_max_words']})")
    for ph in required_placeholders(cfg, fb):
        if ph not in brief["proposal_draft"]:
            problems.append(f"missing placeholder: {ph}")
    return problems


def required_placeholders(cfg, fb: dict | None = None) -> list[str]:
    """Bracketed placeholders the email must keep: `feedback.required_placeholders`, else the first one in the sign-off."""
    fb = fb or settings.get(cfg)
    if "required_placeholders" in (cfg.get("feedback", {}) or {}):
        return list(cfg.get("feedback.required_placeholders") or [])
    found = re.findall(r"\[[^\]]+\]", cfg["seller"]["signoff"])
    return found[:1]


def llm_check(cfg, a: dict, brief: dict) -> list[str]:
    """Layer (b): ask the LLM to list claims and mark each supported or not. Problems only; [] on any failure."""
    from gtm_kit.core.llm import LLMError, ask
    schema = {"type": "object", "properties": {"claims": {"type": "array", "items": {
        "type": "object", "properties": {"text": {"type": "string"}, "supported": {"type": "boolean"},
                                         "evidence": {"type": "string"}},
        "required": ["text", "supported", "evidence"]}}}, "required": ["claims"]}
    prompt = ("List only the factual claims the brief makes about the TARGET COMPANY itself (what it does, where, "
              "who it serves, its hiring) and say whether the SOURCE supports each. A paraphrase counts as "
              "supported (supported=true) if the source states or clearly implies the same thing; evidence = a "
              "short quote from the source, or '' if none. Do NOT list general statements about regulations, "
              "frameworks or the market, opinions, questions, or the sales pitch itself, and do NOT list statements "
              "hedged as an inference ('likely', 'may', 'probably', 'could', 'if'). "
              "Return JSON {claims:[{text, supported, evidence}]}.\n\n"
              f"SOURCE:\n{source_corpus(a)[:6000]}\n\nBRIEF (talking points and email; the reasoning section is "
              "labelled inference and is not checked here):\n"
              + "\n".join(brief["talking_points"]) + f"\n{brief['proposal_draft']}")
    try:
        data = json.loads(ask(prompt, json_schema=schema, timeout_s=60))
        return [f"unsupported claim: {c['text']}" for c in data.get("claims", [])
                if isinstance(c, dict) and c.get("supported") is False]
    except (LLMError, ValueError, TypeError, AttributeError) as e:
        log.warning("%s: LLM brief check failed (%s); deterministic result only", a["domain"], e)
        return []


def check_one(cfg, a: dict, use_llm: bool = True) -> dict | None:
    """Check one account's brief. Returns {status, issues, llm_layer} or None if there is no readable brief."""
    brief = load_brief(cfg, a)
    if brief is None:
        return None
    issues = deterministic(cfg, a, brief)
    from gtm_kit.core import llm
    layer = "skipped"
    if use_llm and not llm.is_mock():
        claims = llm_check(cfg, a, brief)
        if len(claims) > settings.get(cfg)["max_unsupported_claims"]:
            issues += claims
        elif claims:
            log.info("%s: %d unsupported claim(s) tolerated", a["domain"], len(claims))
        layer = "ran"
    return {"status": "fail" if issues else "pass", "issues": issues, "llm_layer": layer}


def run(cfg, conn, accounts: list[dict], use_llm: bool = True) -> dict:
    """Check every account that has a brief and store the result. Never raises."""
    from gtm_kit.core import db
    res = {"checked": 0, "passed": 0, "failed": 0, "pass_rate": None, "llm_layer": "skipped", "failures": {}}
    for a in accounts:
        try:
            r = check_one(cfg, a, use_llm)
            if r is None:
                continue
            db.upsert(conn, a["domain"], {
                "brief_check_status": r["status"], "brief_check_issues": json.dumps(r["issues"]),
                "brief_checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            a["brief_check_status"], a["brief_check_issues"] = r["status"], json.dumps(r["issues"])
            res["checked"] += 1
            res["llm_layer"] = r["llm_layer"] if r["llm_layer"] == "ran" else res["llm_layer"]
            if r["status"] == "pass":
                res["passed"] += 1
            else:
                res["failed"] += 1
                res["failures"][a["domain"]] = r["issues"]
                log.warning("%s: brief needs review: %s", a["domain"], "; ".join(r["issues"]))
        except Exception:
            log.exception("brief check failed for %s", a.get("domain"))
    if res["checked"]:
        res["pass_rate"] = round(res["passed"] / res["checked"], 3)
    log.info("brief check: %d checked, %d passed, %d need review", res["checked"], res["passed"], res["failed"])
    return res


def issues_of(a: dict) -> list[str]:
    """The stored issue list of an account row ([] if none or unreadable)."""
    try:
        return list(json.loads(a.get("brief_check_issues") or "[]"))
    except ValueError:
        return []
