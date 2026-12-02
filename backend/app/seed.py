"""Seed two example sender profiles on first start."""
from __future__ import annotations

from sqlalchemy import select

from .db import SessionLocal
from .models import SenderProfile

SEED_PROFILES = [
    dict(
        name="Fieldnote (SaaS)", sender_name="Jordan Lee", sender_role="Account Executive",
        company_or_self="Fieldnote",
        offer="Fieldnote records sales and operations calls, writes CRM-ready notes, and flags follow-ups automatically.",
        icp="Founders and operations or sales leaders at 20-500 person B2B companies, especially logistics, "
            "supply chain and robotics.",
        exclusions="Other meeting-notes / conversation-intelligence vendors (AI note-takers, call recorders). "
                   "Companies under 10 people.",
        tone="warm", signature="Jordan Lee\nAccount Executive, Fieldnote",
    ),
    dict(
        name="Student - internships", sender_name="Ria Sharma", sender_role="CS undergraduate",
        company_or_self="Self",
        offer="Looking for a summer software engineering internship (backend / data). Built a Python ETL pipeline "
              "processing 2M rows a day for a campus research lab; comfortable with FastAPI, Postgres and React.",
        icp="Engineering leaders and founders at early-stage startups (seed to Series B) building developer tools, "
            "data infrastructure or logistics software.",
        exclusions="Large enterprises (5,000+ employees). Recruiting agencies.",
        tone="direct", signature="Ria Sharma\nCS undergraduate",
    ),
]


def seed_profiles() -> None:
    with SessionLocal() as s:
        if s.scalar(select(SenderProfile.id).limit(1)) is None:
            for p in SEED_PROFILES:
                s.add(SenderProfile(**p))
            s.commit()
