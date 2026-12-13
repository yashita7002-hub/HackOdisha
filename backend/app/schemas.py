"""
Pydantic data contract for the MediCheck API.

Single source of truth for the backend-frontend contract defined in
`.claude/skills/medicheck/skill.md`. Keep mirrored in sync with the
frontend's TypeScript types (`frontend/src/types.ts`).

Stage 5 additions are strictly additive and default safely so existing
frontend consumers expecting only `medicines` and `interactions` continue
working without breaking changes.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Severity = Literal["none", "minor", "moderate", "severe", "unknown"]
InteractionStatus = Literal[
    "DOCUMENTED",
    "NO_DOCUMENTED_INTERACTION",
    "NOT_CHECKED",
    "INSUFFICIENT_OR_CONFLICTING",
]
Confidence = Literal["high", "medium", "low"]
EvidenceCoverageStatus = Literal["available", "partial", "unavailable"]
AgreementStatus = Literal["unanimous", "majority", "disagreement", "insufficient"]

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
    available: bool = True
    error: str | None = None


class EvidenceCitation(BaseModel):
    """Source attribution and verbatim snippet for a retrieved interaction."""

    source: str
    section: str
    snippet: str
    verified: bool = True


class EvidenceCoverage(BaseModel):
    """Feature 2: Structured evidence availability indicator for one pair."""

    status: EvidenceCoverageStatus
    sourcesWithEvidence: list[str] = Field(default_factory=list)
    totalDrugsInPair: int = 2
    summary: str
    note: str
    sectionsSearched: list[str] = Field(default_factory=list)
    termsSearched: list[str] = Field(default_factory=list)
    matchedTerms: list[str] = Field(default_factory=list)
    unmatchedTerms: list[str] = Field(default_factory=list)
    retrievalFailedDrugs: list[str] = Field(default_factory=list)


class EvidenceCoverageSummary(BaseModel):
    """Feature 2: Aggregate evidence availability summary across all pairs."""

    totalPairs: int
    availablePairs: int
    partialPairs: int
    unavailablePairs: int
    overallStatus: EvidenceCoverageStatus
    note: str


class Interaction(BaseModel):
    """Consolidated interaction assessment for one medicine pair."""

    pair: tuple[str, str]
    status: InteractionStatus = "INSUFFICIENT_OR_CONFLICTING"
    severity: Severity
    confidence: Confidence
    needsReview: bool
    explanation: str
    advice: str
    evidenceQuote: str
    modelVotes: list[ModelVote]
    citations: list[EvidenceCitation] = Field(default_factory=list)
    respondingModels: int = 0
    unavailableModels: int = 0
    evidenceCoverage: EvidenceCoverage | None = None


class DuplicateIngredientWarning(BaseModel):
    """Feature 1: Warning when 2+ submitted medicines share a verified generic ingredient."""

    ingredient: str
    sources: list[str]
    warning: str
    needsReview: bool = True


class PairwiseMatrixEntry(BaseModel):
    """Feature 3: Single canonical medicine pair entry in the pairwise matrix."""

    pair: tuple[str, str]
    status: InteractionStatus = "INSUFFICIENT_OR_CONFLICTING"
    severity: Severity
    confidence: Confidence
    needsReview: bool
    evidenceCoverage: EvidenceCoverageStatus
    hasInteraction: bool | None = None


class PairwiseMatrix(BaseModel):
    """Feature 3: Complete non-duplicate n*(n-1)/2 pairwise interaction matrix."""

    medicines: list[str]
    totalPairs: int
    pairs: list[PairwiseMatrixEntry]


class ExplainabilityItem(BaseModel):
    """Feature 4: Structured explainability payload for one medicine pair."""

    pair: tuple[str, str]
    status: InteractionStatus = "INSUFFICIENT_OR_CONFLICTING"
    consensusSeverity: Severity
    confidence: Confidence
    needsReview: bool
    agreementStatus: AgreementStatus
    hasDisagreement: bool
    evidenceCoverage: EvidenceCoverage
    evidenceQuote: str
    evidenceQuoteVerified: bool
    supportingEvidencePreview: str
    modelVotes: list[ModelVote]
    citations: list[EvidenceCitation] = Field(default_factory=list)
    respondingModels: int = 0
    unavailableModels: int = 0
    disclaimer: str


class CheckResponse(BaseModel):
    """Response payload for POST /api/check."""

    medicines: list[dict]  # e.g. [{"input": "Dolo", "generic": "paracetamol"}]
    interactions: list[Interaction]
    duplicateIngredients: list[DuplicateIngredientWarning] = Field(default_factory=list)
    evidenceCoverageSummary: EvidenceCoverageSummary | None = None
    pairwiseMatrix: PairwiseMatrix | None = None
    explainability: list[ExplainabilityItem] = Field(default_factory=list)


class ModelPerformanceStats(BaseModel):
    """Feature 5: Privacy-safe operational statistics for one Featherless model."""

    model: str
    totalCalls: int
    successCount: int
    failureCount: int
    timeoutCount: int
    rateLimitCount: int
    invalidJsonCount: int
    skippedNoEvidenceCount: int
    successRate: float
    failureRate: float
    invalidJsonRate: float
    timeoutRate: float
    rateLimitRate: float
    avgLatencyMs: float
    minLatencyMs: float | None = None
    maxLatencyMs: float | None = None


class AgreementMonitoringStats(BaseModel):
    """Feature 5: Aggregate inter-model agreement statistics (not clinical accuracy)."""

    totalEvaluatedPairs: int
    unanimousCount: int
    majorityCount: int
    disagreementCount: int
    insufficientCount: int
    agreementRate: float
    disagreementRate: float
    note: str


class PerformanceMetricsResponse(BaseModel):
    """Feature 5: Response payload for GET /api/metrics (no patient/medicine data)."""

    models: list[ModelPerformanceStats]
    agreement: AgreementMonitoringStats
