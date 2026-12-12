"""
Multi-model consensus, safety bias, and grounding verification (Member 4).

Combines parallel model votes into a single consolidated Interaction per pair:
- All 3 agree (with usable evidence) -> high confidence
- 2 of 3 agree -> medium confidence (safety bias if dissenting vote is higher)
- All 3 differ -> low confidence + needsReview=True + highest severity
- Grounding check: verifies evidenceQuote appears in the retrieved evidence.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from app.schemas import CheckResponse, Confidence, Interaction, ModelVote, Severity

SEVERITY_RANK: dict[Severity, int] = {
    "unknown": -1,
    "none": 0,
    "minor": 1,
    "moderate": 2,
    "severe": 3,
}

SAFE_DEFAULT_ADVICE = (
    "Consult a doctor or pharmacist and verify this medicine combination "
    "against a trusted drug-interaction reference."
)

DISCLAIMER = (
    "MediCheck is an informational tool grounded in FDA drug labels and is not "
    "a substitute for professional medical advice, diagnosis, or treatment. "
    "Always consult a qualified healthcare provider or pharmacist."
)

NO_EVIDENCE_SENTINEL = "no label evidence found"


def _normalize_ws(text: str) -> str:
    cleaned = (
        text.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _is_quote_grounded(quote: str, evidence_text: str) -> bool:
    """Return True if `quote` is a non-empty verbatim substring of `evidence_text`."""
    q = _normalize_ws(quote).strip('"\' ')
    ev = _normalize_ws(evidence_text)
    if not q or len(q) < 8 or not ev:
        return False
    return q in ev


def _coerce_severity(value: Any) -> Severity:
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in SEVERITY_RANK:
            return cleaned  # type: ignore[return-value]
    return "unknown"


def _parse_pair_key(pair_key: str) -> tuple[str, str]:
    if "||" in pair_key:
        left, right = pair_key.split("||", 1)
        return left.strip(), right.strip()
    return pair_key.strip(), ""


def _has_usable_evidence(evidence_text: Any) -> bool:
    if not isinstance(evidence_text, str):
        return False
    cleaned = evidence_text.strip()
    return bool(cleaned) and cleaned.lower() != NO_EVIDENCE_SENTINEL


def _resolve_pair_consensus(
    pair_entries: list[dict[str, Any]],
    evidence_text: str,
) -> tuple[Severity, Confidence, bool, str, str, str]:
    """
    Compute (severity, confidence, needs_review, explanation, advice, evidence_quote)
    from the 3 model vote entries for a single pair.
    """
    usable_evidence = _has_usable_evidence(evidence_text)
    if not usable_evidence:
        return (
            "unknown",
            "low",
            True,
            "No drug-label evidence was available for this pair, so the interaction remains unknown.",
            SAFE_DEFAULT_ADVICE,
            "",
        )

    severities: list[Severity] = [_coerce_severity(e.get("severity")) for e in pair_entries]
    non_unknown = [s for s in severities if s != "unknown"]

    if not non_unknown:
        return (
            "unknown",
            "low",
            True,
            "All models returned unknown for this pair based on the available label evidence.",
            SAFE_DEFAULT_ADVICE,
            "",
        )

    counts = Counter(non_unknown)
    most_common_sev, top_count = counts.most_common(1)[0]
    max_sev = max(non_unknown, key=lambda s: SEVERITY_RANK[s])

    if len(non_unknown) < 2 and max_sev != "severe":
        return (
            "unknown",
            "low",
            True,
            "Insufficient model agreement (fewer than two models returned a non-unknown assessment), so the interaction remains unknown.",
            SAFE_DEFAULT_ADVICE,
            "",
        )

    has_unknown_vote = len(non_unknown) < len(pair_entries)

    if len(non_unknown) == 3 and top_count == 3:
        final_severity: Severity = most_common_sev
        confidence: Confidence = "high"
        needs_review = final_severity == "severe"
    elif top_count >= 2:
        # Safety bias: if the dissenting vote is higher severity, escalate & flag review
        if SEVERITY_RANK[max_sev] > SEVERITY_RANK[most_common_sev]:
            final_severity = max_sev
            confidence = "medium"
            needs_review = True
        else:
            final_severity = most_common_sev
            confidence = "medium"
            needs_review = (final_severity == "severe") or has_unknown_vote
    else:
        # All differ -> low confidence, needsReview=True, safety bias to highest severity
        final_severity = max_sev
        confidence = "low"
        needs_review = True

    # Pick best explanation, advice, and grounded evidenceQuote from matching votes
    matching = [e for e in pair_entries if _coerce_severity(e.get("severity")) == final_severity]
    candidates = matching or pair_entries

    explanation = next(
        (str(e.get("explanation")).strip() for e in candidates if str(e.get("explanation") or "").strip()),
        "Potential interaction noted in drug-label evidence; review details with a pharmacist.",
    )
    advice = next(
        (str(e.get("advice")).strip() for e in candidates if str(e.get("advice") or "").strip()),
        SAFE_DEFAULT_ADVICE,
    )

    grounded_quote = ""
    quote_search_order = list(candidates) + [e for e in pair_entries if e not in candidates]
    for e in quote_search_order:
        q = str(e.get("evidenceQuote") or "").strip()
        if _is_quote_grounded(q, evidence_text):
            grounded_quote = q
            break

    if not grounded_quote and final_severity != "none":
        # Grounding check failed: downgrade confidence if it was high
        if confidence == "high":
            confidence = "medium"
        needs_review = True

    return final_severity, confidence, needs_review, explanation, advice, grounded_quote


def build_consensus(state: dict[str, Any]) -> dict[str, Any]:
    """
    LangGraph `consensus_node` implementation.
    Expects `state` with `normalized_medicines`, `evidence`, and `votes`.
    Returns `{"result": CheckResponse(...).model_dump()}`.
    """
    normalized_medicines = list(state.get("normalized_medicines") or [])
    evidence_map: dict[str, str] = state.get("evidence") or {}
    vote_records: list[dict[str, Any]] = list(state.get("votes") or [])

    interactions: list[Interaction] = []
    for pair_key, evidence_text in evidence_map.items():
        drug_a, drug_b = _parse_pair_key(pair_key)

        pair_entries: list[dict[str, Any]] = []
        model_votes: list[ModelVote] = []

        for rec in vote_records:
            model_name = str(rec.get("model", "unknown-model"))
            pair_entry = (rec.get("pairs") or {}).get(pair_key)
            if isinstance(pair_entry, dict):
                pair_entries.append(pair_entry)
                vote_sev = _coerce_severity(pair_entry.get("severity"))
                vote_reasoning = str(
                    pair_entry.get("reasoning") or "No reasoning returned by model."
                )
            else:
                pair_entries.append({"severity": "unknown"})
                vote_sev = "unknown"
                vote_reasoning = "Model did not return a vote for this pair."

            model_votes.append(
                ModelVote(
                    model=model_name,
                    severity=vote_sev,
                    reasoning=vote_reasoning,
                )
            )

        (
            final_severity,
            confidence,
            needs_review,
            explanation,
            advice,
            evidence_quote,
        ) = _resolve_pair_consensus(pair_entries, evidence_text)

        interactions.append(
            Interaction(
                pair=(drug_a, drug_b),
                severity=final_severity,
                confidence=confidence,
                needsReview=needs_review,
                explanation=explanation,
                advice=advice,
                evidenceQuote=evidence_quote,
                modelVotes=model_votes,
            )
        )

    # Sort by severity descending (severe -> moderate -> minor -> none -> unknown)
    interactions.sort(key=lambda item: SEVERITY_RANK[item.severity], reverse=True)

    response = CheckResponse(
        medicines=normalized_medicines,
        interactions=interactions,
    )
    return {"result": response.model_dump()}
