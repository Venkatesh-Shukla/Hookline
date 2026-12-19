"""Stage 5: verify every factual sentence against its cited signals; regenerate once on failure."""
from __future__ import annotations

import re

from ..context import RunContext
from ..db import SessionLocal
from ..llm import complete_json
from ..models import Draft, Run
from ..schemas import DraftOut, VerifyOut
from . import draft as draft_stage
from .base import StageResult, load_signals

MAX_WORDS = 120
MAX_SUBJECT_WORDS = 7
MAX_LINKEDIN_CHARS = 300  # LinkedIn's connection-note limit
SPAM_PHRASES = [
    "hope this finds you well", "hope this email finds you", "i hope you're doing well", "act now",
    "limited time", "guaranteed", "100% free", "risk-free", "click here", "no obligation",
    "huge fan", "touch base", "circle back", "synergy", "game-changer", "game changer", "revolutionary",
    "just checking in", "buy now",
]
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
_ASK_DURATION = re.compile(r"\b\d+[- ]?(?:minutes?|mins?)\b", re.I)  # "15-minute call" is an ask, not a claim


class _Num:
    @staticmethod
    def findall(text: str) -> list[str]:
        return _NUM_RE.findall(_ASK_DURATION.sub(" ", text))


_NUM = _Num()


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s.lower())).strip()


def strip_signature(body: str, signature: str) -> str:
    sig = signature.strip()
    if sig and sig in body:
        idx = body.rfind(sig)
        body = body[:idx]
    return body.strip()


def split_sentences(body: str) -> list[str]:
    out = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.endswith(",") and len(line.split()) <= 4:  # greeting "Hi Maya," / sign-off "Best,"
            continue
        out += [p.strip() for p in re.split(r"(?<=[.?!])\s+", line) if p.strip()]
    return out


def match_claim(sentence: str, claims: list[dict]) -> list[str]:
    ns = _norm(sentence)
    for c in claims:
        nc = _norm(c["sentence"])
        if nc and (nc == ns or nc in ns or ns in nc):
            return list(c.get("signal_ids") or [])
    return []


_STOP = set("a an the and or of to for in on with at by from your you our we is are be it that this so".split())


def is_offer_sentence(sentence: str, profile: dict) -> bool:
    """True if the sentence names the sender's company or mostly restates the sender's offer."""
    s = sentence.lower()
    company = (profile.get("company_or_self") or "").strip().lower()
    if company and company != "self" and company in s:
        return True
    words = {w for w in re.findall(r"[a-z]+", s) if w not in _STOP and len(w) > 2}
    offer = {w for w in re.findall(r"[a-z]+", (profile.get("offer") or "").lower()) if w not in _STOP and len(w) > 2}
    return bool(words) and len(words & offer) / len(words) >= 0.5


def heuristic_verdicts(items: list[dict]) -> dict:
    """Offline stand-in for the LLM claim checker (demo mode)."""
    res = []
    for it in items:
        cited_text = " ".join(c["claim"] + " " + c["evidence_snippet"] for c in it["cited"])
        nums = _NUM.findall(it["sentence"])
        factual = bool(it["cited"]) or bool(nums)
        missing = [n for n in nums if n not in cited_text and n.replace(",", "") not in cited_text]
        supported = (not factual) or (bool(it["cited"]) and not missing)
        note = "" if supported else ("not in cited evidence: " + ", ".join(missing) if missing else "no citation")
        res.append({"i": it["i"], "factual": factual, "supported": supported, "note": note})
    return {"results": res}


async def check(ctx: RunContext, out: DraftOut, signals: list[dict]) -> tuple[list[dict], dict, list[str]]:
    by_label = {s["label"]: s for s in signals}
    claims = [c.model_dump() for c in out.claims]
    core = strip_signature(out.body, ctx.profile.get("signature", ""))
    sentences = split_sentences(core)

    items, bad_ids = [], set()
    for i, sent in enumerate(sentences):
        ids = match_claim(sent, claims)
        cited = []
        for lab in ids:
            s = by_label.get(lab)
            if not s:
                bad_ids.add(lab)
            elif s["excluded_reason"]:
                bad_ids.add(lab)
            else:
                cited.append({"label": lab, "claim": s["claim"], "evidence_snippet": s["evidence_snippet"]})
        items.append({"i": i, "sentence": sent, "signal_ids": ids, "cited": cited})

    verdicts = (await complete_json(ctx, "verify_claims", {
        "offer": ctx.profile.get("offer", ""),
        "sentences": items}, VerifyOut, mock_fn=lambda: heuristic_verdicts(items))).results
    for v in verdicts:  # code backstop: an uncited, number-free sentence about the sender's own offer isn't a claim
        it = next((x for x in items if x["i"] == v.i), None)
        if it and not it["signal_ids"] and not _NUM.findall(it["sentence"]) and is_offer_sentence(it["sentence"], ctx.profile):
            v.factual, v.supported, v.note = False, True, ""
    vmap = {v.i: v for v in verdicts}

    checked, failures = [], []
    for it in items:
        v = vmap.get(it["i"])
        supported = v.supported if v else False
        note = v.note if v else "not checked"
        factual = v.factual if v else True
        # code check: every number must appear in a cited snippet/claim
        cited_text = " ".join(c["claim"] + " " + c["evidence_snippet"] for c in it["cited"])
        missing = [n for n in _NUM.findall(it["sentence"])
                   if n not in cited_text and n.replace(",", "") not in cited_text]
        if missing:
            supported, factual = False, True
            note = (note + "; " if note else "") + "number(s) not in cited evidence: " + ", ".join(missing)
        bad = [x for x in it["signal_ids"] if x in bad_ids]
        if bad:
            supported = False
            note = (note + "; " if note else "") + "cites unknown/excluded signal " + ", ".join(bad)
        checked.append({"sentence": it["sentence"], "signal_ids": it["signal_ids"], "factual": factual,
                        "supported": supported, "note": note})
        if not supported:
            failures.append(f'Unsupported sentence: "{it["sentence"]}" ({note})')

    body_l = out.body.lower()
    linkedin = ctx.profile.get("message_type") == "linkedin"
    checks = {
        "message_type": "linkedin" if linkedin else "email",
        "char_count": len(out.body.strip()),
        "word_count": len(core.split()),
        "subject_words": len(out.subject.split()),
        "spam_flags": [p for p in SPAM_PHRASES if p in body_l or p in out.subject.lower()],
        "exclamations": out.body.count("!") + out.subject.count("!"),
        "bad_signal_ids": sorted(bad_ids),
        "unsupported_count": sum(not c["supported"] for c in checked),
        "factual_count": sum(c["factual"] for c in checked),
    }
    if linkedin:
        if checks["char_count"] > MAX_LINKEDIN_CHARS:
            failures.append(f"Note is {checks['char_count']} characters; must be <= {MAX_LINKEDIN_CHARS}")
    else:
        if checks["word_count"] > MAX_WORDS:
            failures.append(f"Body is {checks['word_count']} words; must be <= {MAX_WORDS}")
        if checks["subject_words"] > MAX_SUBJECT_WORDS:
            failures.append(f"Subject is {checks['subject_words']} words; must be <= {MAX_SUBJECT_WORDS}")
    if checks["spam_flags"]:
        failures.append("Remove spammy phrases: " + ", ".join(checks["spam_flags"]))
    if checks["exclamations"]:
        failures.append("Remove exclamation marks")
    return checked, checks, failures


def _store(draft_id: int, claims: list, checks: dict) -> None:
    with SessionLocal() as s:
        d = s.get(Draft, draft_id)
        d.claims, d.checks = claims, checks
        s.commit()


def _confidence(hook: dict, checks: dict) -> float:
    fc = max(checks["factual_count"], 1)
    supported_ratio = 1 - checks["unsupported_count"] / fc
    return round(0.6 * min(1.0, (hook.get("total_score") or 0) / 0.8) + 0.4 * supported_ratio, 2)


async def run(ctx: RunContext) -> StageResult:
    from ..events import emit

    signals = load_signals(ctx.run_id)
    out: DraftOut = ctx.scratch["draft_out"]
    hook = ctx.scratch["hook"]
    saved = ctx.scratch["draft_saved"]

    claims, checks, failures = await check(ctx, out, signals)
    _store(saved["id"], claims, checks)
    regenerated = False
    if failures:
        emit(ctx.run_id, "verify", "running",
             f"{len(failures)} problem(s) found — regenerating draft once", {"failures": failures})
        out = await draft_stage.generate(ctx, hook, signals, feedback=failures)
        saved = draft_stage.save_draft(ctx.run_id, out, hook["id"])
        claims, checks, failures = await check(ctx, out, signals)
        _store(saved["id"], claims, checks)
        regenerated = True

    conf = _confidence(hook, checks)
    with SessionLocal() as s:
        r = s.get(Run, ctx.run_id)
        r.confidence = conf
        s.commit()
    payload = {"draft_version": saved["version"], "claims": claims, "checks": checks,
               "failures": failures, "regenerated": regenerated}
    if failures:
        return StageResult("warn", f"{checks['unsupported_count']} unsupported sentence(s) remain after retry "
                                   "— highlighted for review", payload, stop_status="drafted",
                           final_reason="Draft needs review: some sentences could not be verified against sources.")
    suffix = " after one regeneration" if regenerated else ""
    size = f"{checks['char_count']} characters" if checks["message_type"] == "linkedin" \
        else f"{checks['word_count']} words"
    return StageResult("ok", f"All {checks['factual_count']} factual sentences supported{suffix}; {size}",
                       payload, stop_status="drafted",
                       final_reason="Draft ready for review. Every factual sentence is backed by a cited source.")
