"""Stage 4: write the email or LinkedIn note from the chosen hook."""
from __future__ import annotations

from sqlalchemy import func, select

from ..context import RunContext
from ..db import SessionLocal
from ..llm import complete_json
from ..models import Draft, Run
from ..schemas import DraftOut
from .base import StageResult, load_signals, prompt_signal


EMAIL_RULES = ("Format: a cold EMAIL. Body <= 120 words (excluding signature). Subject <= 7 words, specific, "
               "no clickbait.")
LINKEDIN_RULES = ("Format: a LinkedIn connection NOTE. The whole note, signature included, must be <= 300 "
                  "characters. Set `subject` to an empty string. 2-3 short sentences.")


def pick_hook(ctx: RunContext, signals: list[dict]) -> dict | None:
    with SessionLocal() as s:
        chosen_id = ctx.override_signal_id or s.get(Run, ctx.run_id).chosen_signal_id
    return next((x for x in signals if x["id"] == chosen_id and not x["excluded_reason"]), None)


async def generate(ctx: RunContext, hook: dict, signals: list[dict], feedback: list[str] | None = None) -> DraftOut:
    support = sorted([x for x in signals if not x["excluded_reason"] and x["id"] != hook["id"]],
                     key=lambda x: -(x["total_score"] or 0))[:4]
    fb = ""
    if feedback:
        fb = ("\nA previous draft FAILED verification. Fix every problem below; remove any claim you "
              "cannot support from the signals:\n- " + "\n- ".join(feedback))
    mock_key = "draft_retry" if feedback else f"draft_{hook['label']}"
    if not feedback and ctx.fixture and mock_key not in ctx.fixture.get("llm", {}):
        mock_key = "draft"
    linkedin = ctx.profile.get("message_type") == "linkedin"
    out = await complete_json(ctx, "draft", {
        "sender": {k: ctx.profile.get(k) for k in ("sender_name", "about")},
        "goal": ctx.profile.get("goal") or "start a conversation",
        "prospect": {"name": ctx.prospect_name, "company": ctx.prospect_company or "unknown"},
        "hook": prompt_signal(hook), "support": [prompt_signal(x) for x in support] or "(none)",
        "format": LINKEDIN_RULES if linkedin else EMAIL_RULES,
        "signature": ctx.profile.get("signature", ""), "feedback": fb,
    }, DraftOut, slot="draft", mock_key=mock_key)
    if linkedin:
        out.subject = ""
    # Don't trust the model with the signature: enforce it in code.
    sig = (ctx.profile.get("signature") or "").strip()
    if sig and sig not in out.body:
        out.body = out.body.rstrip() + "\n\n" + sig
    return out


def save_draft(run_id: str, out: DraftOut, hook_id: int, claims: list | None = None,
               checks: dict | None = None) -> dict:
    with SessionLocal() as s:
        v = (s.scalar(select(func.max(Draft.version)).where(Draft.run_id == run_id)) or 0) + 1
        d = Draft(run_id=run_id, version=v, subject=out.subject.strip(), body=out.body.strip(),
                  hook_signal_id=hook_id, claims=claims or [c.model_dump() for c in out.claims], checks=checks)
        s.add(d)
        s.commit()
        return {"id": d.id, "version": v, "subject": d.subject, "body": d.body}


async def run(ctx: RunContext) -> StageResult:
    signals = load_signals(ctx.run_id)
    hook = pick_hook(ctx, signals)
    if not hook:
        return StageResult("fail", "No usable hook signal", stop_status="failed",
                           final_reason="The chosen hook signal is missing or excluded.")
    out = await generate(ctx, hook, signals)
    ctx.scratch["draft_out"] = out
    ctx.scratch["hook"] = hook
    ctx.scratch["draft_saved"] = save_draft(ctx.run_id, out, hook["id"])
    size = f"{len(out.body)} characters" if ctx.profile.get("message_type") == "linkedin" \
        else f"{len(out.body.split())} words"
    return StageResult("ok", f"Draft v{ctx.scratch['draft_saved']['version']} written from {hook['label']} "
                             f"({hook['type'].replace('_', ' ')}), {size}",
                       {"subject": out.subject, "body": out.body, "hook_label": hook["label"],
                        "version": ctx.scratch["draft_saved"]["version"]})
