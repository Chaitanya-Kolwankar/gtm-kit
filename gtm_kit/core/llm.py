"""Single gateway for all LLM calls: ask(prompt, json_schema=None) -> str.

LLM_PROVIDER picks the backend (free tiers only, no paid calls):
    mock         deterministic offline outputs, valid for any JSON schema (default with no keys)
    gemini       Google Gemini via google-genai (GEMINI_API_KEY)
    groq         Groq, OpenAI-compatible (GROQ_API_KEY)
    openrouter   OpenRouter, ":free" models only (OPENROUTER_API_KEY); paid models are refused
LLM_MODEL optionally overrides the default model. If LLM_PROVIDER is unset the first provider
with a key is used, else mock. Callers only use ask(), LLMError and is_mock(), so swapping the
provider never touches scoring or research code. SDK retries are off; ask() retries once itself.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

import requests

from gtm_kit.core.config import load_env

logger = logging.getLogger(__name__)

# min_interval_s keeps us under each free tier (gemini 15 req/min; groq 8k tokens/min).
PROVIDERS: dict[str, dict[str, Any]] = {
    "mock": {"model": "mock-1", "min_interval_s": 0.0},
    "gemini": {"model": "gemini-3.5-flash-lite", "min_interval_s": 4.5, "key": "GEMINI_API_KEY"},
    "groq": {"model": "openai/gpt-oss-120b", "min_interval_s": 4.5, "key": "GROQ_API_KEY",
             "url": "https://api.groq.com/openai/v1/chat/completions"},
    "openrouter": {"model": "nvidia/nemotron-3.5-super-vl:free", "min_interval_s": 4.5,
                   "key": "OPENROUTER_API_KEY", "url": "https://openrouter.ai/api/v1/chat/completions"},
}
_RETRY_BACKOFF_S = 2.0
_BUSY_BACKOFF_S = 10.0  # 429 rate limited / 503 overloaded
_gemini_client = None
_last_call_at = 0.0


class LLMError(Exception):
    """Raised when an LLM request fails after one retry, or the provider is misconfigured."""


class _HTTPStatusError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status_code = status


def provider() -> str:
    """The active provider name, resolved at call time from the environment."""
    load_env()
    p = os.getenv("LLM_PROVIDER", "").strip().lower()
    if p:
        if p not in PROVIDERS:
            raise LLMError(f"LLM_PROVIDER must be one of {sorted(PROVIDERS)}, got {p!r}")
        return p
    for name in ("gemini", "groq", "openrouter"):
        if os.getenv(PROVIDERS[name]["key"], "").strip():
            return name
    return "mock"


def model() -> str:
    return os.getenv("LLM_MODEL", "").strip() or PROVIDERS[provider()]["model"]


def is_mock() -> bool:
    try:
        return provider() == "mock"
    except LLMError:
        return False


def _wait_rate_limit(min_interval: float) -> None:
    global _last_call_at
    wait_s = min_interval - (time.monotonic() - _last_call_at)
    if _last_call_at > 0.0 and wait_s > 0.0:
        time.sleep(wait_s)
    _last_call_at = time.monotonic()


# ---------- mock provider ----------

def _mock_value(schema: dict, key: str = "value") -> Any:
    """A deterministic value that satisfies a (simple) JSON schema."""
    t = schema.get("type")
    if "enum" in schema:
        return schema["enum"][0]
    if t == "object":
        return {k: _mock_value(v, k) for k, v in schema.get("properties", {}).items()}
    if t == "array":
        item = schema.get("items", {"type": "string"})
        return [_mock_value(item, key)] if "enum" in item else [_mock_value(item, key) for _ in range(3)]
    if t == "boolean":
        return True
    if t in ("integer", "number"):
        return 1
    if key == "proposal_draft":
        return ("Hi {first name},\n\n[mock LLM] This is a deterministic placeholder email so the pipeline "
                "runs without an API key. Set LLM_PROVIDER and a free key to get a real draft.\n\nBest,\n[AE name]")
    return f"[mock LLM] placeholder for {key}"


def _call_mock(prompt: str, json_schema: dict | None) -> str:
    if json_schema is not None:
        return json.dumps(_mock_value(json_schema))
    m = re.search(r"^Name: (.+)$", prompt, re.M)
    r = re.search(r"^Score reasons: (.+)$", prompt, re.M)
    name = m.group(1).strip() if m else "This account"
    first = r.group(1).split(";")[0].rsplit(" (", 1)[0].strip() if r else "it matches the profile"
    return f"[mock LLM] {name}: {first}."


# ---------- real providers ----------

def _call_gemini(prompt: str, json_schema: dict | None, timeout_s: float) -> str:
    global _gemini_client
    from google import genai
    from google.genai import types

    if _gemini_client is None:  # SDK's own retry loop off: we retry once ourselves
        _gemini_client = genai.Client(
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)))
    kwargs: dict[str, Any] = {"model": model(), "input": prompt, "timeout": timeout_s}
    if json_schema is not None:
        kwargs["response_format"] = {"type": "text", "mime_type": "application/json", "schema": json_schema}
    return _gemini_client.interactions.create(**kwargs).output_text or ""


def _call_openai_compatible(name: str, prompt: str, json_schema: dict | None, timeout_s: float) -> str:
    cfg = PROVIDERS[name]
    key = os.getenv(cfg["key"], "").strip()
    body: dict[str, Any] = {"model": model(), "messages": [{"role": "user", "content": prompt}]}
    if json_schema is not None:
        body["messages"][0]["content"] += (
            "\n\nReturn only a JSON object matching this JSON schema:\n" + json.dumps(json_schema))
        body["response_format"] = {"type": "json_object"}
    if name == "groq" and model().startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"  # fewer hidden tokens against the 8k tokens/min cap
    r = requests.post(cfg["url"], json=body, timeout=timeout_s, headers={"Authorization": f"Bearer {key}"})
    if r.status_code != 200:
        raise _HTTPStatusError(r.status_code, f"HTTP {r.status_code}")
    return r.json()["choices"][0]["message"]["content"] or ""


def ask(prompt: str, *, json_schema: dict | None = None, timeout_s: float = 30.0) -> str:
    """Send prompt to the configured provider; one retry on failure; return stripped text."""
    name = provider()
    cfg = PROVIDERS[name]
    if name == "openrouter" and not model().endswith(":free"):
        raise LLMError(f"OpenRouter model must be a free ':free' model (no paid calls), got {model()!r}")
    if "key" in cfg and not os.getenv(cfg["key"], "").strip():
        raise LLMError(f"{cfg['key']} is not set (LLM_PROVIDER={name})")
    if name == "mock":
        return _call_mock(prompt, json_schema)
    last_msg, last_exc = "LLMError", None
    for attempt in (1, 2):
        _wait_rate_limit(cfg["min_interval_s"])
        try:
            if name == "gemini":
                text = _call_gemini(prompt, json_schema, timeout_s).strip()
            else:
                text = _call_openai_compatible(name, prompt, json_schema, timeout_s).strip()
            if not text:
                raise LLMError("empty output")
            return text
        except Exception as exc:  # network, HTTP, SDK or empty output
            last_exc = exc
            status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            last_msg = f"{type(exc).__name__} (status={status})" if isinstance(status, int) else type(exc).__name__
            if attempt == 1:
                delay = _BUSY_BACKOFF_S if status in (429, 503) else _RETRY_BACKOFF_S
                logger.warning("LLM %s attempt 1 failed (%s); retrying in %.0fs", name, last_msg, delay)
                time.sleep(delay)
            else:
                logger.warning("LLM %s attempt 2 failed (%s)", name, last_msg)
    raise LLMError(last_msg) from last_exc
