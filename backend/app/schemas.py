"""Pydantic schemas: API payloads and validated LLM outputs."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ---------- LLM outputs ----------


class Candidate(BaseModel):
    full_name: str
    person_summary: str
    title: str | None = None
    company_name: str
    domain: str | None = None
    evidence_urls: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    left_company: bool = False
    current_company: str | None = None


class ResolveOut(BaseModel):
    candidates: list[Candidate]


SignalType = Literal[
    "funding", "hiring", "product_launch", "press", "person_content",
    "role_change", "company_news", "pasted_context", "interest", "other",
]


class ExtractedSignal(BaseModel):
    source_index: int
    type: SignalType
    about: Literal["person", "company"]
    claim: str
    evidence_snippet: str
    published_at: str | None = None


class ExtractOut(BaseModel):
    signals: list[ExtractedSignal]


class SignalJudgement(BaseModel):
    label: str
    specificity: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    sensitive: bool = False
    sensitive_reason: str | None = None


class RankOut(BaseModel):
    judgements: list[SignalJudgement]


class FitOut(BaseModel):
    fit: Literal["good", "weak", "disqualify"]
    reason: str


class DraftClaim(BaseModel):
    sentence: str
    signal_ids: list[str] = Field(default_factory=list)


class DraftOut(BaseModel):
    subject: str
    body: str
    claims: list[DraftClaim] = Field(default_factory=list)


class ClaimVerdict(BaseModel):
    i: int
    factual: bool
    supported: bool
    note: str = ""


class VerifyOut(BaseModel):
    results: list[ClaimVerdict]


# ---------- API ----------


class RunCreate(BaseModel):
    prospect_name: str = Field(min_length=1, max_length=200)
    prospect_company: str = Field(min_length=1, max_length=200)
    prospect_domain: str | None = None
    pasted_context: str | None = Field(default=None, max_length=8000)
    sender_profile_id: int
    access_code: str | None = None


class ResolveIn(BaseModel):
    candidate_index: int


class RegenerateIn(BaseModel):
    signal_id: int


class DraftPatch(BaseModel):
    edited_body: str


class ProfileIn(BaseModel):
    name: str
    sender_name: str
    sender_role: str = ""
    company_or_self: str = ""
    offer: str = ""
    icp: str = ""
    exclusions: str = ""
    tone: Literal["warm", "direct", "formal"] = "warm"
    signature: str = ""
