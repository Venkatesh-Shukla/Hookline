"""Hookline CLI.

  python -m app.cli "Maya Okafor" --website https://... [--linkedin URL] [--paste "..."]
                    --me "Ria Sharma" --about "CS student who..." --goal "Ask about an internship" [--linkedin-note]
  python -m app.cli --fixture        # run the built-in examples and compare final statuses to expectations
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from sqlalchemy import select

from .context import find_fixture, load_fixtures
from .db import SessionLocal, init_db
from .models import Draft, Run, RunEvent
from .pipeline.base import load_signals
from .pipeline.runner import execute

ICON = {"ok": "✓", "warn": "⚠", "fail": "✕", "skipped": "–", "running": "…"}


def _p(s: str = "") -> None:
    print(s.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8", "replace"))


def create_run(f: dict) -> str:
    with SessionLocal() as s:
        r = Run(prospect_name=f["name"], prospect_company=f.get("company") or "",
                linkedin_url=f.get("linkedin_url") or None, website_url=f.get("website_url") or None,
                pasted_context=f.get("paste") or None, sender_name=f["sender_name"],
                sender_context=f["sender_context"], goal=f["goal"], message_type=f.get("message_type", "email"),
                client_ip="cli", is_demo=find_fixture(f["name"], [f.get("linkedin_url"), f.get("website_url")]) is not None)
        s.add(r)
        s.commit()
        return r.id


def print_run(run_id: str, verbose: bool = True) -> None:
    with SessionLocal() as s:
        r = s.get(Run, run_id)
        events = s.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)).all()
        draft = s.scalars(select(Draft).where(Draft.run_id == run_id).order_by(Draft.version.desc())).first()
    for e in events:
        if e.status == "running":
            continue
        dur = f" ({e.duration_ms} ms)" if e.duration_ms is not None else ""
        _p(f"  {ICON.get(e.status, '?')} {e.stage:<17} {e.summary}{dur}")
    _p(f"\n  STATUS: {r.status}   personalisation: {r.personalisation_level}   confidence: {r.confidence}")
    if r.final_reason:
        _p(f"  {r.final_reason}")
    if not verbose:
        return
    sigs = {x["label"]: x for x in load_signals(run_id)}
    excl = [x for x in sigs.values() if x["excluded_reason"]]
    if excl:
        _p("\n  Excluded signals:")
        for x in excl:
            _p(f"    {x['label']} [{x['excluded_reason']}] {x['claim']}")
    if draft and r.status in ("drafted", "approved"):
        _p(f"\n  Subject: {draft.subject or '(LinkedIn note)'}\n")
        for line in draft.body.splitlines():
            _p("    " + line)
        _p("\n  Claims:")
        for c in draft.claims or []:
            mark = "✓" if c.get("supported") else "✕"
            ids = ",".join(c.get("signal_ids") or []) or "-"
            _p(f"    {mark} [{ids}] {c['sentence']}" + (f"  <-- {c['note']}" if not c.get('supported') else ""))
        used = {i for c in draft.claims or [] for i in (c.get("signal_ids") or [])}
        _p("\n  Sources:")
        for lab in sorted(used):
            if lab in sigs:
                _p(f"    {lab}: {sigs[lab]['source_title']} - {sigs[lab]['source_url']}")
    _p(f"\n  usage: tokens {r.llm_tokens_in}/{r.llm_tokens_out}, pages read {r.fetch_calls}, "
       f"est ${r.est_cost_usd:.4f}, {r.duration_ms} ms")


async def run_one(f: dict, verbose: bool = True) -> str:
    run_id = create_run(f)
    _p(f"\n=== {f['name']}  (run {run_id[:8]})")
    status = await execute(run_id)
    print_run(run_id, verbose)
    return status


async def run_fixtures() -> int:
    results = []
    for f in load_fixtures():
        status = await run_one(f)
        results.append((f, status, status == f["expected"]))
    _p("\n" + "=" * 78)
    for f, status, ok in results:
        _p(f"{f['key']:<16}{f['name']:<16}{status:<22}{'PASS' if ok else 'FAIL'}")
    passed = sum(r[2] for r in results)
    _p(f"\n{passed}/{len(results)} examples behave as expected")
    return 0 if passed == len(results) else 1


def main() -> None:
    ap = argparse.ArgumentParser(prog="hookline")
    ap.add_argument("name", nargs="?", help="who the message is for")
    ap.add_argument("--company", default="")
    ap.add_argument("--linkedin")
    ap.add_argument("--website")
    ap.add_argument("--paste", help="pasted LinkedIn About / post text")
    ap.add_argument("--me", help="your name (used as the signature)")
    ap.add_argument("--about", help="who you are / what you offer")
    ap.add_argument("--goal", help="what you want from the message")
    ap.add_argument("--linkedin-note", action="store_true", help="write a LinkedIn note instead of an email")
    ap.add_argument("--fixture", action="store_true", help="run the built-in examples")
    ap.add_argument("-v", "--verbose-logs", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO if a.verbose_logs else logging.WARNING)
    init_db()
    if a.fixture:
        raise SystemExit(asyncio.run(run_fixtures()))
    if not (a.name and a.me and a.about and a.goal and (a.linkedin or a.website or a.paste)):
        ap.error("name, --me, --about, --goal and at least one of --linkedin/--website/--paste are required")
    asyncio.run(run_one({"name": a.name, "company": a.company, "linkedin_url": a.linkedin, "website_url": a.website,
                         "paste": a.paste, "sender_name": a.me, "sender_context": a.about, "goal": a.goal,
                         "message_type": "linkedin" if a.linkedin_note else "email"}))


if __name__ == "__main__":
    main()
