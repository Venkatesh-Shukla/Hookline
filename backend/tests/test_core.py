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
    ctx = RunContext(run_id="t", prospect_name="A", profile={"signature": "J"})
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


def test_link_validation():
    from app.pipeline.read_links import validate_linkedin, validate_website
    assert validate_linkedin("https://www.linkedin.com/in/jane-doe-123/") is None
    assert validate_linkedin("https://linkedin.com/company/acme")  # not a profile
    assert validate_linkedin("https://evil.example/linkedin.com/in/x")
    assert validate_website("https://janedoe.dev") is None
    for bad in ("ftp://x.com", "http://localhost:8000", "http://127.0.0.1", "http://10.0.0.5/admin",
                "http://user:pw@site.com", "https://www.linkedin.com/in/x", "http://intranet"):
        assert validate_website(bad), bad


def test_name_match_guards_wrong_links():
    from app.pipeline.read_links import mentions_person
    assert mentions_person("Hi, I'm Jane Doe and I build compilers.", "Jane Doe")
    assert not mentions_person("Tidewell Studio. Packaging design.", "Priya Raman")


def test_linkedin_note_length_limit():
    ctx = RunContext(run_id="t", prospect_name="A", profile={"signature": "J", "message_type": "linkedin"})
    out = DraftOut(subject="", body="Hi A, " + "word " * 70 + "\n\nJ", claims=[])
    from app import config
    config.settings.llm_provider = "mock"
    _, checks, failures = asyncio.run(check(ctx, out, []))
    assert checks["char_count"] > 300 and any("characters" in f for f in failures)


def test_read_links_live_logic(monkeypatch):
    """Blocked LinkedIn -> skipped with a paste hint; wrong website -> skipped; right website -> used."""
    from app.pipeline import read_links
    pages = {
        "https://www.linkedin.com/in/jane-doe": "Title: LinkedIn\nSign in to LinkedIn ... authwall ... Join now",
        "https://wrong.example": "Title: Acme\n" + "Acme builds widgets. " * 30,
        "https://janedoe.dev": "Title: Jane Doe\nI'm Jane Doe. I maintain a Rust compiler plugin. " * 5,
    }

    async def fake_fetch(ctx, url):
        return pages.get(url)

    monkeypatch.setattr(read_links, "fetch_text", fake_fetch)
    ctx = RunContext(run_id="t", prospect_name="Jane Doe", linkedin_url="https://www.linkedin.com/in/jane-doe",
                     website_url="https://wrong.example")
    res = asyncio.run(read_links.run(ctx))
    assert res.stop_status == "insufficient_signal"
    assert {x["status"] for x in res.payload["links"]} == {"blocked", "skipped"}

    ctx.website_url = "https://janedoe.dev"
    res = asyncio.run(read_links.run(ctx))
    assert res.stop_status is None and [s["kind"] for s in ctx.sources] == ["website"]


def test_bare_list_reply_is_wrapped():
    from app.llm import _extract_json
    from app.schemas import VerifyOut
    raw = '[{"i": 0, "factual": true, "supported": true, "note": ""}]'
    assert VerifyOut.model_validate_json(_extract_json(raw, VerifyOut)).results[0].supported
