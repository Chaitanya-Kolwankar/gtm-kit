"""'Why now' line: one LLM sentence a BDR can say on the call, with a template fallback."""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def template(acct: dict, reasons: list[str]) -> str:
    top = "; ".join(r.rsplit(" (", 1)[0] for r in reasons[:2])
    return f"{acct.get('name') or acct['domain']}: {top}."


def make(cfg, acct: dict, reasons: list[str], use_llm: bool = True) -> tuple[str, bool]:
    """Return (sentence, llm_ok). Falls back to the template on any LLM failure."""
    if use_llm:
        try:
            from gtm_kit.core.llm import LLMError, ask
            from gtm_kit.feedback import settings
            banned = ", ".join(settings.get(cfg)["banned_words"])
            prompt = (
                "Write ONE sentence (max 30 words) a BDR can say on a cold call to explain why now is a "
                f"good time to talk to this company about {cfg['seller']['sells']}. "
                f"Write it in English, plain and specific, do not use these words: {banned}. "
                "Use ONLY the facts below. Do not invent numbers, customers, news or funding.\n"
                f"Name: {acct.get('name')}\nDescription: {acct.get('description')}\n"
                f"Industry: {acct.get('industry_guess')}\nCountry: {acct.get('country_guess')}\n"
                f"Public {cfg['page_probe']['short_label']}: {'yes' if acct.get('has_page') else 'no'}\n"
                f"Hiring signal: {acct.get('signal_text') if acct.get('hiring_signal') else 'none found'}\n"
                f"Score reasons: {'; '.join(reasons)}\nReply with the sentence only."
            )
            out = ask(prompt).strip().strip('"')
            if out:
                return out.splitlines()[0], True
        except Exception as e:  # LLMError or anything unexpected: never crash scoring
            log.warning("%s: why_now LLM failed (%s), using template", acct.get("domain"), e)
    return template(acct, reasons), False
