"""AE research brief and first-email draft for the top accounts: strict JSON, validated, one retry.

The allowed `likely_items` come from `brief.offer_items` in the config (frameworks, products, use
cases...). The prompt is a module-level template; edit PROMPT to change the brief's voice.
"""
from __future__ import annotations

import json
import logging
from datetime import date

from gtm_kit.feedback import settings

log = logging.getLogger(__name__)
# Bump when PROMPT changes; stored with each brief so check pass rates can be compared across versions.
PROMPT_VERSION = "v2"
REQUIRED_KEYS = ["likely_items", "reasoning", "talking_points", "proposal_draft"]
PROMPT = (
    "You are preparing a {seller} account executive ({context}) for a call. Use ONLY the facts below; "
    "do not invent prices, customers, news, funding or headcount. Return JSON with: "
    "likely_items (the {label} that apply, from the allowed list), reasoning (why these {label}, 2-3 sentences), "
    "talking_points (exactly 3 strings), proposal_draft (a short first email from a {seller} AE, "
    "120-180 words, no prices). The email must start with exactly the greeting 'Hi {{first name}},' "
    "(literally, including the braces; never a person's name) and its last line must be exactly '{signoff}' "
    "(keep the square brackets). Never use a person's name anywhere. "
    "Do not use these words: {banned}. "
    "{extra} Write everything in English.\n"
    "Company: {name} ({domain})\nDescription: {description}\n"
    "Industry: {industry}\nCountry: {country}\nPublic {page}: {has_page}\n"
    "Hiring signal: {signal}\nScore: {score} ({reasons})\nWhy now: {why_now}"
)


def schema(cfg) -> dict:
    return {
        "type": "object",
        "properties": {
            "likely_items": {"type": "array", "items": {"type": "string", "enum": cfg["brief"]["offer_items"]}},
            "reasoning": {"type": "string"},
            "talking_points": {"type": "array", "items": {"type": "string"}},
            "proposal_draft": {"type": "string"},
        },
        "required": REQUIRED_KEYS,
    }


def validate(cfg, data) -> str | None:
    """Return an error message, or None if the brief JSON is valid."""
    if not isinstance(data, dict):
        return "top level must be a JSON object"
    for k in REQUIRED_KEYS:
        if k not in data:
            return f"missing key {k}"
    allowed = cfg["brief"]["offer_items"]
    fw = data["likely_items"]
    if not isinstance(fw, list) or not fw or any(f not in allowed for f in fw):
        return f"likely_items must be a non-empty list drawn from {allowed}"
    for k in ("reasoning", "proposal_draft"):
        if not isinstance(data[k], str) or not data[k].strip():
            return f"{k} must be a non-empty string"
    tp = data["talking_points"]
    if not isinstance(tp, list) or len(tp) != 3 or not all(isinstance(t, str) and t.strip() for t in tp):
        return "talking_points must be exactly 3 non-empty strings"
    return None


def build_prompt(cfg, a: dict) -> str:
    b, s = cfg["brief"], cfg["seller"]
    return PROMPT.format(
        seller=s["name"], context=b["context"], label=b["offer_items_label"].lower(),
        signoff=s["signoff"], banned=", ".join(settings.get(cfg)["banned_words"]), extra=b["extra_rules"], name=a.get("name"), domain=a["domain"],
        description=a.get("description"), industry=a.get("industry_guess"), country=a.get("country_guess"),
        page=cfg["page_probe"]["short_label"], has_page="yes" if a.get("has_page") else "no",
        signal=a.get("signal_text") if a.get("hiring_signal") else "none found",
        score=a.get("score"), reasons=a.get("score_reasons"), why_now=a.get("why_now"))


def style_problems(cfg, data: dict) -> str | None:
    """Rule breaks worth one regeneration: a banned word, or the email not ending with the signoff."""
    text = " ".join([data.get("reasoning", ""), *data.get("talking_points", []), data.get("proposal_draft", "")]).lower()
    banned = [w for w in settings.get(cfg)["banned_words"] if w.lower() in text]
    probs = []
    if banned:
        probs.append(f"it uses banned words ({', '.join(banned)}); rephrase without them")
    signoff = cfg["seller"]["signoff"]
    if signoff and signoff not in data.get("proposal_draft", ""):
        probs.append(f"the email must end with exactly '{signoff}'")
    return "; ".join(probs) or None


def get_brief(cfg, a: dict) -> dict | None:
    """Ask once, validate, retry once with the error appended. None means skip.

    A structurally valid brief that only breaks a style rule (banned word, missing signoff) is regenerated
    once; if the retry still breaks it, the better-formed answer is kept and the brief check flags it."""
    from gtm_kit.core.llm import LLMError, ask
    prompt = build_prompt(cfg, a)
    fallback = None
    for attempt in (1, 2):
        try:
            data = json.loads(ask(prompt, json_schema=schema(cfg), timeout_s=60))
            err = validate(cfg, data)
        except LLMError as e:
            log.warning("%s: brief LLM failed: %s", a["domain"], e)
            return fallback
        except ValueError as e:
            err = f"invalid JSON: {e}"
        if err is None:
            style = style_problems(cfg, data)
            if style is None:
                return data
            fallback = data
            err = style
        log.warning("%s: brief needs another try (attempt %d): %s", a["domain"], attempt, err)
        prompt = build_prompt(cfg, a) + f"\n\nYour previous answer had a problem: {err}. Fix it and return valid JSON only."
    return fallback


def write_brief(cfg, a: dict, b: dict) -> str:
    """Write the Markdown brief; return its path relative to the client's out folder."""
    out = cfg.out_dir / "briefs"
    out.mkdir(parents=True, exist_ok=True)
    md = [
        f"# {a.get('name')} ({a['domain']})", "",
        f"**Score:** {a.get('score')}   **Owner:** {a.get('owner')}", "",
        "**Score reasons:**", *[f"- {r}" for r in (a.get("score_reasons") or "").split("; ") if r], "",
        f"**Why now:** {a.get('why_now')}", "",
        f"**{cfg['brief']['offer_items_label']}:** {', '.join(b['likely_items'])}", "",
        "## Reasoning", b["reasoning"], "",
        "## Talking points", *[f"{i}. {t}" for i, t in enumerate(b["talking_points"], 1)], "",
        "## Proposal draft", b["proposal_draft"], "",
        "---",
        "Facts used: homepage fetch, page probe, careers page and the score rules. No CRM data.",
        f"Generated: {date.today().isoformat()} (prompt {PROMPT_VERSION})", "",
    ]
    (out / f"{a['domain']}.md").write_text("\n".join(md), encoding="utf-8")
    return f"briefs/{a['domain']}.md"


def run_briefs(cfg, conn, ranked: list[dict], top_n: int, use_llm: bool = True) -> dict:
    """Write briefs for the top N ranked accounts; store brief_path. Never raises."""
    from gtm_kit.core import db
    summary = {"requested": 0, "written": 0, "skipped": 0, "domains": []}
    if not use_llm:
        log.info("briefs skipped (--no-llm)")
        return summary
    top = ranked[:top_n]
    summary["requested"] = len(top)
    for a in top:
        try:
            b = get_brief(cfg, a)
            if b is None:
                summary["skipped"] += 1
                log.warning("%s: brief skipped", a["domain"])
                continue
            rel = write_brief(cfg, a, b)
            db.upsert(conn, a["domain"], {"brief_path": rel, "brief_prompt_version": PROMPT_VERSION,
                                          "brief_check_status": None, "brief_check_issues": None,
                                          "brief_checked_at": None})
            a["brief_path"], a["brief_prompt_version"] = rel, PROMPT_VERSION
            a["brief_check_status"] = a["brief_check_issues"] = None
            summary["written"] += 1
            summary["domains"].append(a["domain"])
        except Exception as e:
            summary["skipped"] += 1
            log.warning("%s: brief failed: %s", a["domain"], e)
    return summary
