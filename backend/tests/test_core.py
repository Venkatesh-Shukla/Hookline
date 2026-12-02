"""Unit tests for the code-side guarantees (no network, no LLM)."""
import asyncio
import datetime as dt

from app.context import RunContext
from app.pipeline.extract_signals import is_verbatim
from app.pipeline.rank_signals import recency_score, sensitive_hit, total_score
from app.pipeline.verify import check, split_sentences, strip_signature
from app.schemas import DraftOut

TODAY = dt.date(2026, 12, 2)


def test_verbatim_tolerates_whitespace_and_smart_quotes():
    text = 'He said “we doubled\n the team” last year.'
    assert is_verbatim('"we doubled the team"', text)
    assert not is_verbatim("we tripled the team", text)


def test_recency_curve():
    assert recency_score((TODAY - dt.timedelta(days=10)).isoformat(), TODAY) == 1.0
    assert recency_score((TODAY - dt.timedelta(days=400)).isoformat(), TODAY) == 0.0
    assert 0 < recency_score((TODAY - dt.timedelta(days=180)).isoformat(), TODAY) < 1
    assert recency_score(None) == 0.3


def test_sensitive_backstop():
    assert sensitive_hit("Company announced layoffs affecting 200 staff") == "layoffs"
    assert sensitive_hit("A supplier filed a lawsuit") == "legal"
    assert sensitive_hit("Launched a new scheduling product") is None


def test_total_score_formula():
    sc = {"relevance": 1, "recency": 1, "specificity": 1, "personal": 1, "safety": 1}
    assert total_score(sc) == 1.0


def test_sentence_split_skips_greeting_and_signature():
    body = "Hi Maya,\n\nFirst point. Second point?\n\nJordan Lee\nAE, Fieldnote"
    core = strip_signature(body, "Jordan Lee\nAE, Fieldnote")
    assert split_sentences(core) == ["First point.", "Second point?"]


def test_verifier_flags_number_not_in_evidence():
    ctx = RunContext(run_id="t", prospect_name="A", prospect_company="B", prospect_domain=None,
                     pasted_context=None, profile={"signature": "J"}, fixture=None)
    signals = [{"label": "S1", "claim": "Raised $12 million.", "evidence_snippet": "raised $12 million",
                "excluded_reason": None}]
    out = DraftOut(subject="Hello there", body="Hi A,\n\nCongrats on the $12 million raise and 50 hires.\n\nWorth a 15-minute call?\n\nJ",
                   claims=[{"sentence": "Congrats on the $12 million raise and 50 hires.", "signal_ids": ["S1"]}])

    # force demo-mode heuristics regardless of local .env
    from app import config
    config.settings.llm_provider = "mock"
    claims, checks, failures = asyncio.run(check(ctx, out, signals))
    assert checks["unsupported_count"] == 1
    assert "50" in claims[0]["note"]
    assert claims[1]["supported"]  # "15-minute call" ask is not a factual claim
