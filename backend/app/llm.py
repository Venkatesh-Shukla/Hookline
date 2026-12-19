"""Thin, swappable LLM wrapper.

complete_json(): renders a prompt file from app/prompts, calls the configured provider,
validates the JSON reply against a Pydantic schema and retries once with the error appended.

Providers: anthropic (official SDK), openai, gemini (plain HTTPS), mock (offline demo fixtures).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Callable, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import MODEL_PRICES, settings
from .context import RunContext

log = logging.getLogger("hookline.llm")
PROMPTS_DIR = Path(__file__).parent / "prompts"
LLM_TIMEOUT = 60.0
T = TypeVar("T", bound=BaseModel)

# Models that support Anthropic's server-side refusal fallback.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1", "claude-opus-5"}


class LLMError(RuntimeError):
    pass


def render(prompt_name: str, variables: dict) -> str:
    text = (PROMPTS_DIR / f"{prompt_name}.md").read_text(encoding="utf-8")
    for k, v in variables.items():
        if not isinstance(v, str):
            v = json.dumps(v, ensure_ascii=False, indent=2)
        text = text.replace("{{" + k + "}}", v)
    return text


def _model(slot: str) -> str:
    return settings.llm_model_draft if slot == "draft" else settings.llm_model_fast


def _track(ctx: RunContext, model: str, tin: int, tout: int) -> None:
    ctx.tokens_in += tin
    ctx.tokens_out += tout
    pin, pout = MODEL_PRICES.get(model, (0.0, 0.0))
    ctx.cost_usd += tin / 1e6 * pin + tout / 1e6 * pout


# ---------------- providers ----------------

_anthropic_client = None


async def _call_anthropic(model: str, system: str, user: str, slot: str) -> tuple[str, int, int]:
    global _anthropic_client
    import anthropic

    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(
            api_key=settings.llm_api_key or None, timeout=LLM_TIMEOUT, max_retries=1)
    kwargs = dict(
        model=model,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": "medium" if slot == "draft" else "low"},
    )
    if model in _FALLBACK_MODELS:
        resp = await _anthropic_client.beta.messages.create(
            betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    else:
        resp = await _anthropic_client.messages.create(**kwargs)
    if resp.stop_reason == "refusal":
        raise LLMError("Model declined the request")
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    return text, resp.usage.input_tokens, resp.usage.output_tokens


async def _call_openai(model: str, system: str, user: str, json_mode: bool) -> tuple[str, int, int]:
    body: dict = {"model": model, "messages": [{"role": "system", "content": system},
                                               {"role": "user", "content": user}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as c:
        r = await c.post("https://api.openai.com/v1/chat/completions", json=body,
                         headers={"Authorization": f"Bearer {settings.llm_api_key}"})
        r.raise_for_status()
        d = r.json()
    u = d.get("usage", {})
    return d["choices"][0]["message"]["content"], u.get("prompt_tokens", 0), u.get("completion_tokens", 0)


class RateLimited(LLMError):
    def __init__(self, msg: str, retry_after: float | None):
        super().__init__(msg)
        self.retry_after = retry_after


def _http_client() -> httpx.AsyncClient:  # indirection so tests can inject a MockTransport
    return httpx.AsyncClient(timeout=LLM_TIMEOUT)


def _gemini_retry_delay(r: httpx.Response) -> float | None:
    if r.headers.get("retry-after", "").isdigit():
        return float(r.headers["retry-after"])
    try:
        for det in r.json().get("error", {}).get("details", []):
            if "RetryInfo" in det.get("@type", "") and det.get("retryDelay"):
                return float(str(det["retryDelay"]).rstrip("s"))
    except Exception:
        pass
    return None


async def _call_gemini(model: str, system: str, user: str, json_mode: bool) -> tuple[str, int, int]:
    body: dict = {"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": user}]}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    async with _http_client() as c:
        r = await c.post(url, json=body, headers={"x-goog-api-key": settings.llm_api_key})
    if r.status_code in (429, 503):
        raise RateLimited(f"Gemini {'rate limit' if r.status_code == 429 else 'overloaded'} ({r.status_code})",
                          _gemini_retry_delay(r))
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message", r.text[:300])
        except Exception:
            msg = r.text[:300]
        hint = " Check LLM_API_KEY." if r.status_code in (400, 401, 403) and "key" in msg.lower() else ""
        hint += " Check LLM_MODEL_* names in AI Studio." if r.status_code == 404 else ""
        raise LLMError(f"Gemini error {r.status_code}: {msg}{hint}")
    d = r.json()
    cands = d.get("candidates") or []
    parts = (cands[0].get("content") or {}).get("parts") if cands else None
    if not parts:
        reason = (cands[0].get("finishReason") if cands else None) or \
                 (d.get("promptFeedback") or {}).get("blockReason") or "empty response"
        raise LLMError(f"Gemini returned no content ({reason})")
    u = d.get("usageMetadata", {})
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    # thinking tokens are billed as output
    return text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)


_pace_lock = asyncio.Lock()
_last_call = 0.0


async def _pace() -> None:
    """Spaces calls to stay under LLM_MAX_RPM (avoids free-tier 429s instead of reacting to them)."""
    global _last_call
    if settings.llm_max_rpm <= 0:
        return
    gap = 60.0 / settings.llm_max_rpm
    async with _pace_lock:
        loop = asyncio.get_running_loop()
        wait = _last_call + gap - loop.time()
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call = loop.time()


MAX_RATE_LIMIT_WAIT = 60.0


async def _call(ctx: RunContext, model: str, system: str, user: str, slot: str,
                json_mode: bool) -> tuple[str, int, int]:
    p = settings.llm_provider
    transport_retry_used = False
    for attempt in range(5):
        await _pace()
        try:
            if p == "anthropic":
                return await asyncio.wait_for(_call_anthropic(model, system, user, slot), LLM_TIMEOUT * 2.5)
            if p == "openai":
                return await _call_openai(model, system, user, json_mode)
            if p == "gemini":
                return await _call_gemini(model, system, user, json_mode)
            raise LLMError(f"Unknown LLM_PROVIDER '{p}'")
        except RateLimited as e:
            wait = e.retry_after if e.retry_after is not None else min(5 * 2 ** attempt, 40)
            if wait > MAX_RATE_LIMIT_WAIT or attempt == 4:
                raise LLMError(f"{e}. The free-tier quota looks exhausted (per-day or per-minute). "
                               "Wait a bit and retry, lower usage, or use a paid key.") from e
            _notify(ctx, f"{e} — waiting {wait:.0f}s, then retrying (attempt {attempt + 2}/5)")
            await asyncio.sleep(wait + 0.5)
        except (httpx.TransportError, httpx.HTTPStatusError, asyncio.TimeoutError) as e:
            if transport_retry_used or p == "anthropic":
                raise LLMError(f"LLM call failed: {e!r}") from e
            transport_retry_used = True
            await asyncio.sleep(2)
    raise LLMError("LLM call failed after retries")


def _notify(ctx: RunContext, msg: str) -> None:
    log.warning("run=%s %s", ctx.run_id[:8], msg)
    stage = ctx.scratch.get("stage")
    if stage:
        from .events import emit
        emit(ctx.run_id, stage, "running", msg)


SYSTEM_JSON = ("You are a careful research assistant inside Hookline, a tool that drafts cold emails "
               "grounded only in cited public sources. Reply with a single JSON object and nothing else.")
SYSTEM_TEXT = "You are a careful writing assistant inside Hookline."


def _extract_json(text: str, schema: type[BaseModel] | None = None) -> str:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    # Models sometimes return a bare list for a schema whose only field is a list: wrap it instead of retrying.
    if schema is not None and text.startswith("["):
        fields = list(schema.model_fields)
        if len(fields) == 1:
            try:
                return json.dumps({fields[0]: json.loads(text)})
            except ValueError:
                pass
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start != -1 and end != -1 else text


async def complete_json(ctx: RunContext, prompt_name: str, variables: dict, schema: type[T],
                        slot: str = "fast", mock_key: str | None = None,
                        mock_fn: Callable[[], dict] | None = None) -> T:
    if ctx.demo:
        return schema.model_validate(_mock(ctx, prompt_name, mock_key, mock_fn, variables))

    model = _model(slot)
    user = render(prompt_name, variables)
    user += ("\n\nReturn ONLY a JSON object matching this JSON Schema:\n"
             + json.dumps(schema.model_json_schema()))
    last_err = ""
    for attempt in range(2):
        prompt = user if not last_err else (
            user + f"\n\nYour previous reply was invalid: {last_err}\nReturn corrected JSON only.")
        text, tin, tout = await _call(ctx, model, SYSTEM_JSON, prompt, slot, json_mode=True)
        _track(ctx, model, tin, tout)
        try:
            return schema.model_validate_json(_extract_json(text, schema))
        except (ValidationError, ValueError) as e:
            last_err = str(e)[:1500]
            log.warning("%s: invalid JSON (attempt %s): %s", prompt_name, attempt + 1, last_err[:200])
    raise LLMError(f"{prompt_name}: model returned invalid JSON twice")


async def complete_text(ctx: RunContext, prompt_name: str, variables: dict, slot: str = "draft") -> str:
    if ctx.demo:
        return str(_mock(ctx, prompt_name, None, None, variables))
    model = _model(slot)
    text, tin, tout = await _call(ctx, model, SYSTEM_TEXT, render(prompt_name, variables), slot, json_mode=False)
    _track(ctx, model, tin, tout)
    return text


# ---------------- mock (offline demo) ----------------

def _mock(ctx: RunContext, prompt_name: str, mock_key: str | None,
          mock_fn: Callable[[], dict] | None, variables: dict) -> dict:
    """Demo mode: canned model replies from the fixture; all code-side checks still run for real."""
    # rough token accounting so cost/usage UI has numbers to show (cost stays 0)
    ctx.tokens_in += len(render(prompt_name, variables)) // 4
    if mock_fn is not None:
        out = mock_fn()
    else:
        if not ctx.fixture:
            raise LLMError("Demo mode (LLM_PROVIDER=mock) only supports the demo prospects. "
                           "Set LLM_PROVIDER and keys in .env for live research.")
        canned = ctx.fixture.get("llm", {})
        key = mock_key if mock_key and mock_key in canned else prompt_name
        if key not in canned:
            raise LLMError(f"Demo fixture has no canned reply for '{key}'")
        out = canned[key]
    ctx.tokens_out += len(json.dumps(out)) // 4
    return out
