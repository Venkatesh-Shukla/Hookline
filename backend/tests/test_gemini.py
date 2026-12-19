"""Gemini provider: rate-limit backoff, JSON validation, thinking-token accounting, safety blocks.
Uses httpx.MockTransport, so no network or key is needed."""
import asyncio
import json

import httpx
import pytest

from app import llm
from app.config import settings
from app.context import RunContext
from pydantic import BaseModel


def _ctx():
    return RunContext(run_id="test-run", prospect_name="A")


class FitOut(BaseModel):  # small schema used only to exercise JSON validation
    fit: str
    reason: str


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "llm_api_key", "k")
    monkeypatch.setattr(settings, "llm_model_fast", "gemini-2.5-flash")
    monkeypatch.setattr(settings, "llm_max_rpm", 0)
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(s)

    monkeypatch.setattr(llm.asyncio, "sleep", fake_sleep)

    def install(handler):
        monkeypatch.setattr(llm, "_http_client",
                            lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return install, sleeps


def _ok(obj):
    return httpx.Response(200, json={
        "candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 50, "thoughtsTokenCount": 200},
    })


def test_rate_limit_then_success(gemini):
    install, sleeps = gemini
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        assert req.headers["x-goog-api-key"] == "k"
        assert req.url.path.endswith("/models/gemini-2.5-flash:generateContent")
        body = json.loads(req.content)
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        if len(calls) == 1:
            return httpx.Response(429, json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "7s"}]}})
        return _ok({"fit": "good", "reason": "fits"})

    install(handler)
    ctx = _ctx()
    out = asyncio.run(llm.complete_json(ctx, "rank_signals", {"sender": {}, "prospect": {}, "signals": []}, FitOut))
    assert out.fit == "good"
    assert len(calls) == 2
    assert 7.5 in sleeps  # honoured Gemini's retryDelay
    assert ctx.tokens_in == 1000 and ctx.tokens_out == 250  # thinking tokens billed as output
    assert ctx.cost_usd > 0


def test_invalid_json_retried_once_then_ok(gemini):
    install, _ = gemini
    n = {"i": 0}

    def handler(req):
        n["i"] += 1
        if n["i"] == 1:
            return _ok({"fit": "maybe"})  # fails Literal validation
        return _ok({"fit": "weak", "reason": "partial"})

    install(handler)
    out = asyncio.run(llm.complete_json(_ctx(), "rank_signals", {"sender": {}, "prospect": {}, "signals": []}, FitOut))
    assert out.fit == "weak" and n["i"] == 2


def test_safety_block_gives_readable_error(gemini):
    install, _ = gemini
    install(lambda req: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(llm.LLMError, match="SAFETY"):
        asyncio.run(llm.complete_json(_ctx(), "rank_signals", {"sender": {}, "prospect": {}, "signals": []}, FitOut))


def test_daily_quota_fails_fast(gemini):
    install, sleeps = gemini
    install(lambda req: httpx.Response(429, json={"error": {"details": [
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "3600s"}]}}))
    with pytest.raises(llm.LLMError, match="quota"):
        asyncio.run(llm.complete_json(_ctx(), "rank_signals", {"sender": {}, "prospect": {}, "signals": []}, FitOut))
    assert not sleeps  # doesn't sit waiting an hour
