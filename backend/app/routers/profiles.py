from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..db import SessionLocal
from ..models import SenderProfile
from ..schemas import ProfileIn

router = APIRouter(prefix="/api/profiles", tags=["profiles"])
FIELDS = list(ProfileIn.model_fields)


def pdict(p: SenderProfile) -> dict:
    return {"id": p.id, **{f: getattr(p, f) for f in FIELDS}}


@router.get("")
def list_profiles():
    with SessionLocal() as s:
        return [pdict(p) for p in s.scalars(select(SenderProfile).order_by(SenderProfile.id))]


@router.post("")
def create_profile(body: ProfileIn):
    with SessionLocal() as s:
        p = SenderProfile(**body.model_dump())
        s.add(p)
        s.commit()
        return pdict(p)


@router.put("/{pid}")
def update_profile(pid: int, body: ProfileIn):
    with SessionLocal() as s:
        p = s.get(SenderProfile, pid)
        if not p:
            raise HTTPException(404, "Profile not found.")
        for k, v in body.model_dump().items():
            setattr(p, k, v)
        s.commit()
        return pdict(p)
