"""Hookline CLI.

  python -m app.cli "Maya Okafor" "Lumen Freight" [--domain x.com] [--profile "Fieldnote (SaaS)"] [--paste "..."]
  python -m app.cli --fixture        # run all demo prospects and compare final statuses to expectations
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from sqlalchemy import select

from .config import settings
from .context import load_fixtures
from .db import SessionLocal, init_db
from .models import Draft, Run, RunEvent, SenderProfile
from .pipeline.base import load_signals
from .pipeline.resolve_identity import identity_from_candidate, save_identity
from .pipeline.runner import execute
from .seed import seed_profiles

ICON = {"ok": "✓", "warn": "⚠", "fail": "✕", "needs_input": "⏸", "skipped": "–", "running": "…"}


def _p(s: str = "") -> None:
    print(s.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8", "replace"))


def get_profile_id(name: str | None) -> int:
    with SessionLocal() as s:
        q = select(SenderProfile)
        if name:
            q = q.where(SenderProfile.name == name)
        p = s.scalars(q.order_by(SenderProfile.id)).first()
        if not p:
            raise SystemExit(f"No sender profile named {name!r}")
        return p.id


def create_run(name: str, company: str, profile_id: int, domain: str | None = None, paste: str | None = None) -> str:
    with SessionLocal() as s:
        r = Run(prospect_name=name, prospect_company=company, prospect_domain=domain,
                pasted_context=paste, sender_profile_id=profile_id, client_ip="cli")
        s.add(r)
        s.commit()
        return r.id


def resolve_candidate(run_id: str, idx: int) -> None:
    with SessionLocal() as s:
        r = s.get(Run, run_id)
        cands = (r.resolved_identity or {}).get("pending_candidates") or []
        company = r.prospect_company
    save_identity(run_id, identity_from_candidate(cands[idx], company))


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
        _p(f"\n  Subject: {draft.subject}\n")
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
    _p(f"\n  usage: tokens {r.llm_tokens_in}/{r.llm_tokens_out}, searches {r.search_calls}, "
       f"fetches {r.fetch_calls}, est ${r.est_cost_usd:.4f}, {r.duration_ms} ms")


async def run_one(name: str, company: str, profile: str | None, domain: str | None, paste: str | None,
                  pick: int | None = None, verbose: bool = True) -> tuple[str, str | None]:
    run_id = create_run(name, company, get_profile_id(profile), domain, paste)
    _p(f"\n=== {name} @ {company}  (run {run_id[:8]})")
    status = await execute(run_id)
    first = status
    if status == "needs_input":
        print_run(run_id, verbose=False)
        with SessionLocal() as s:
            cands = (s.get(Run, run_id).resolved_identity or {}).get("pending_candidates") or []
        _p("\n  Candidates:")
        for i, c in enumerate(cands):
            _p(f"    [{i}] {c['full_name']} - {c.get('title')} @ {c['company_name']} (conf {c['confidence']})")
        if pick is None:
            try:
                pick = int(input("  Pick candidate #: "))
            except (EOFError, ValueError):
                _p("  (no selection — run left waiting for input)")
                return first, None
        _p(f"  -> picked [{pick}], resuming from gather_signals\n")
        resolve_candidate(run_id, pick)
        status = await execute(run_id, start_at="gather_signals")
    print_run(run_id, verbose)
    return first, status


async def run_fixtures() -> int:
    if not settings.demo_mode:
        _p("Note: --fixture uses the fictional demo prospects; set LLM_PROVIDER=mock to run them offline.")
    results = []
    for f in load_fixtures():
        first, after = await run_one(f["name"], f["company"], f.get("profile"), None, None,
                                     pick=f.get("pick_candidate"))
        ok = first == f["expected"] and (f.get("expected_after_pick") is None or after == f["expected_after_pick"])
        results.append((f, first, after, ok))
    _p("\n" + "=" * 78)
    _p(f"{'#':<3}{'scenario':<52}{'result':<20}")
    for f, first, after, ok in results:
        res = first if f.get("expected_after_pick") is None else f"{first} -> {after}"
        _p(f"{f['key']:<3}{f['scenario'][:50]:<52}{res:<28}{'PASS' if ok else 'FAIL'}")
    passed = sum(r[3] for r in results)
    _p(f"\n{passed}/{len(results)} scenarios behave as expected")
    return 0 if passed == len(results) else 1


def main() -> None:
    ap = argparse.ArgumentParser(prog="hookline")
    ap.add_argument("name", nargs="?")
    ap.add_argument("company", nargs="?")
    ap.add_argument("--domain")
    ap.add_argument("--profile")
    ap.add_argument("--paste", help="pasted LinkedIn post / About text")
    ap.add_argument("--fixture", action="store_true", help="run all demo prospects")
    ap.add_argument("-v", "--verbose-logs", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO if a.verbose_logs else logging.WARNING)
    init_db()
    seed_profiles()
    if a.fixture:
        raise SystemExit(asyncio.run(run_fixtures()))
    if not (a.name and a.company):
        ap.error("name and company are required (or use --fixture)")
    asyncio.run(run_one(a.name, a.company, a.profile, a.domain, a.paste))


if __name__ == "__main__":
    main()
