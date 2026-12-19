"""Pydantic schemas: API payloads and validated LLM outputs."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ---------- LLM outputs ----------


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
    prospect_company: str | None = Field(default=None, max_length=200)
    linkedin_url: str | None = Field(default=None, max_length=300)
    website_url: str | None = Field(default=None, max_length=300)
    pasted_context: str | None = Field(default=None, max_length=8000)
    sender_name: str = Field(min_length=1, max_length=120)
    sender_context: str = Field(min_length=1, max_length=2000)
    goal: str = Field(min_length=1, max_length=500)
    message_type: Literal["email", "linkedin"] = "email"


class RegenerateIn(BaseModel):
    signal_id: int


class DraftPatch(BaseModel):
    edited_body: str = Field(max_length=5000)
