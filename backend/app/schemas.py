"""
Pydantic data contract for the MediCheck API.

Single source of truth for the backend-frontend contract defined in
`.claude/skills/medicheck/skill.md`. Keep mirrored in sync with the
frontend's TypeScript types (`frontend/src/types.ts`).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Severity = Literal["none", "minor", "moderate", "severe", "unknown"]
Confidence = Literal["high", "medium", "low"]

MAX_MEDICINES = 6


class CheckRequest(BaseModel):
    """Request payload for POST /api/check."""

    medicines: list[str] = Field(
        ...,
        min_length=1,
        max_length=MAX_MEDICINES,
        description=f"List of 1 to {MAX_MEDICINES} medicine names (brand or generic).",
    )
    language: str = Field(
        default="en",
        min_length=2,
        max_length=16,
        description="Output language code (e.g. 'en', 'hi', 'or').",
    )

    @field_validator("medicines")
    @classmethod
    def validate_medicines(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if isinstance(item, str) and item.strip()]
        if not cleaned:
            raise ValueError("medicines must contain at least one non-empty medicine name.")
        if len(cleaned) != len(value):
            raise ValueError("medicines cannot contain blank entries.")
        return cleaned

    @field_validator("language")
    @classmethod
    def validate_language(cls, value: str) -> str:
        cleaned = value.strip().lower()
        return cleaned or "en"


class ModelVote(BaseModel):
    """Single model's vote for one medicine pair."""

    model: str
    severity: Severity
    reasoning: str


class Interaction(BaseModel):
    """Consolidated interaction assessment for one medicine pair."""

    pair: tuple[str, str]
    severity: Severity
    confidence: Confidence
    needsReview: bool
    explanation: str
    advice: str
    evidenceQuote: str
    modelVotes: list[ModelVote]


class CheckResponse(BaseModel):
    """Response payload for POST /api/check."""

    medicines: list[dict]  # e.g. [{"input": "Dolo", "generic": "paracetamol"}]
    interactions: list[Interaction]
