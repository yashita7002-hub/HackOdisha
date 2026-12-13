"""
Features 2, 3, and 4 for MediCheck:
- Feature 2: Evidence coverage indicator (available / partial / unavailable)
- Feature 3: Pairwise interaction matrix (all unique n*(n-1)/2 pairs)
- Feature 4: Explainability dashboard support (votes, disagreement, grounding)

Safety rules:
- Evidence coverage is strictly distinct from clinical confidence.
- Absence of retrieved evidence NEVER implies absence of interaction.
- Never invent explanations, clinical severities, or evidence quotes.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from typing import Any

from app.schemas import (
    AgreementStatus,
    EvidenceCoverage,
    EvidenceCoverageStatus,
    EvidenceCoverageSummary,
    ExplainabilityItem,
    Interaction,
    InteractionStatus,
    MAX_MEDICINES,
    ModelVote,
    PairwiseMatrix,
    PairwiseMatrixEntry,
)

NO_EVIDENCE_SENTINEL = "no label evidence found"
MAX_EVIDENCE_PREVIEW_CHARS = 600

COVERAGE_SAFETY_NOTE = (
    "Evidence coverage reflects retrieved drug-label text availability only "
    "and is distinct from clinical confidence or proof of safety."
)

UNAVAILABLE_EVIDENCE_NOTE = (
    "No matching drug-label evidence was retrieved. Absence of evidence does NOT "
    "mean absence of interaction; severity remains unknown pending professional review."
)

EXPLAINABILITY_DISCLAIMER = (
    "Decision support grounded in retrieved FDA drug-label text only—not clinical "
    "validation or medical advice. Model agreement does not prove medical correctness. "
    "Consult a doctor or pharmacist."
)

_LABEL_HEADER_RE = re.compile(r"\[([^\]]+?)\s+label(?:\s*\|[^\]]+)?\]", re.IGNORECASE)

_DRUG_ALIASES: dict[str, tuple[str, ...]] = {
    "paracetamol": ("paracetamol", "acetaminophen"),
    "acetaminophen": ("acetaminophen", "paracetamol"),
    "salbutamol": ("salbutamol", "albuterol"),
    "levosalbutamol": ("levosalbutamol", "levalbuterol"),
    "adrenaline": ("adrenaline", "epinephrine"),
    "frusemide": ("frusemide", "furosemide"),
}


def _normalize_ws(text: str) -> str:
    cleaned = (
        text.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def is_quote_verified(quote: str, evidence_text: str) -> bool:
    """Verify `quote` appears verbatim (>=8 normalized chars) in retrieved evidence."""
    q = _normalize_ws(quote).strip('"\' ')
    ev = _normalize_ws(evidence_text)
    if not q or len(q) < 8 or not ev:
        return False
    return q in ev


def has_usable_evidence(evidence_text: Any) -> bool:
    """Return True only when real retrieved evidence text is present."""
    if not isinstance(evidence_text, str):
        return False
    cleaned = evidence_text.strip()
    return bool(cleaned) and cleaned.lower() != NO_EVIDENCE_SENTINEL


def canonical_pair(drug_a: str, drug_b: str) -> tuple[str, str]:
    """Return a canonical sorted lowercase pair tuple."""
    a, b = sorted((drug_a.strip().lower(), drug_b.strip().lower()))
    return (a, b)


# ---------------------------------------------------------------------------
# Feature 2: Evidence coverage indicator
# ---------------------------------------------------------------------------


def assess_evidence_coverage(
    drug_a: str,
    drug_b: str,
    evidence_text: Any,
    pair_meta: dict[str, Any] | None = None,
) -> EvidenceCoverage:
    """
    Compute structured evidence availability for a single medicine pair from
    actual retrieved drug-label text and structured source metadata.
    """
    a, b = canonical_pair(drug_a, drug_b)

    if isinstance(pair_meta, dict) and pair_meta:
        sections_searched = list(pair_meta.get("sections_searched") or [])
        terms_searched = list(pair_meta.get("terms_searched") or [])
        matched_terms = list(pair_meta.get("matched_terms") or [])
        unmatched_terms = list(pair_meta.get("unmatched_terms") or [])
        failed_drugs = list(pair_meta.get("retrieval_failed_drugs") or [])
        retrieved_a = bool(pair_meta.get("label_retrieved_a"))
        retrieved_b = bool(pair_meta.get("label_retrieved_b"))
        struct_hits = list(pair_meta.get("structured_hits") or [])

        sources: list[str] = []
        if retrieved_a:
            sources.append(a)
        if retrieved_b:
            sources.append(b)
        for hit in struct_hits:
            src_name = str(
                getattr(hit, "source", None)
                or (hit.get("source") if isinstance(hit, dict) else "")
            ).strip()
            if src_name and src_name not in sources:
                sources.append(src_name)

        if retrieved_a and retrieved_b:
            status: EvidenceCoverageStatus = "available"
            summary = f"Drug-label safety sections retrieved and searched for both {a} and {b}."
            note = COVERAGE_SAFETY_NOTE
        elif len(sources) >= 1:
            status = "partial"
            missing = b if retrieved_a else a
            if missing in failed_drugs:
                summary = (
                    f"Partial evidence coverage: label retrieved for {sources[0]}, "
                    f"but retrieval failed for {missing}."
                )
            else:
                summary = (
                    f"Partial evidence coverage: label retrieved for {sources[0]}, "
                    f"but no usable label sections were found for {missing}."
                )
            note = COVERAGE_SAFETY_NOTE
        else:
            status = "unavailable"
            if failed_drugs:
                summary = f"Retrieval failed for: {', '.join(failed_drugs)}."
            else:
                summary = "No supporting drug-label evidence retrieved for either medicine."
            note = UNAVAILABLE_EVIDENCE_NOTE

        return EvidenceCoverage(
            status=status,
            sourcesWithEvidence=sources,
            totalDrugsInPair=2,
            summary=summary,
            note=note,
            sectionsSearched=sections_searched,
            termsSearched=terms_searched,
            matchedTerms=matched_terms,
            unmatchedTerms=unmatched_terms,
            retrievalFailedDrugs=failed_drugs,
        )

    if not has_usable_evidence(evidence_text):
        return EvidenceCoverage(
            status="unavailable",
            sourcesWithEvidence=[],
            totalDrugsInPair=2,
            summary="No supporting drug-label evidence retrieved for either medicine.",
            note=UNAVAILABLE_EVIDENCE_NOTE,
        )

    text = str(evidence_text).strip()
    headers = {m.group(1).strip().lower() for m in _LABEL_HEADER_RE.finditer(text)}

    sources: list[str] = []
    if headers:
        for drug in (a, b):
            aliases = _DRUG_ALIASES.get(drug, (drug,))
            if any(alias in headers for alias in aliases):
                sources.append(drug)
    else:
        # Unformatted raw evidence text (e.g., direct test fixture): check drug mentions
        lower_text = text.lower()
        for drug in (a, b):
            aliases = _DRUG_ALIASES.get(drug, (drug,))
            if any(re.search(rf"\b{re.escape(alias)}\b", lower_text) for alias in aliases):
                sources.append(drug)

    if len(sources) >= 2:
        status: EvidenceCoverageStatus = "available"
        summary = f"Supporting drug-label evidence retrieved for both {a} and {b}."
    elif len(sources) == 1:
        status = "partial"
        missing = b if sources[0] == a else a
        summary = (
            f"Partial evidence coverage: label text retrieved for {sources[0]}, "
            f"but no matching snippet found in {missing}'s label."
        )
    else:
        status = "partial"
        summary = "Partial evidence coverage: retrieved label snippet available without per-drug source headers."

    return EvidenceCoverage(
        status=status,
        sourcesWithEvidence=sources,
        totalDrugsInPair=2,
        summary=summary,
        note=COVERAGE_SAFETY_NOTE,
    )


def summarize_evidence_coverage(
    coverages: list[EvidenceCoverage],
) -> EvidenceCoverageSummary:
    """Build an aggregate evidence coverage summary across all evaluated pairs."""
    total = len(coverages)
    available = sum(1 for c in coverages if c.status == "available")
    partial = sum(1 for c in coverages if c.status == "partial")
    unavailable = sum(1 for c in coverages if c.status == "unavailable")

    if total == 0 or (available == 0 and partial == 0):
        overall: EvidenceCoverageStatus = "unavailable"
    elif available == total:
        overall = "available"
    else:
        overall = "partial"

    return EvidenceCoverageSummary(
        totalPairs=total,
        availablePairs=available,
        partialPairs=partial,
        unavailablePairs=unavailable,
        overallStatus=overall,
        note=COVERAGE_SAFETY_NOTE,
    )


# ---------------------------------------------------------------------------
# Feature 3: Pairwise interaction matrix
# ---------------------------------------------------------------------------


def _collect_canonical_generics(
    generics: list[str],
    interactions: list[Interaction],
    evidence_map: dict[str, str],
) -> list[str]:
    """Return sorted unique canonical generic names capped at MAX_MEDICINES."""
    ordered: list[str] = []
    seen: set[str] = set()

    for g in generics:
        if not isinstance(g, str):
            continue
        cleaned = g.strip().lower()
        if cleaned and cleaned != "unknown" and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)

    # Also include drugs from interactions/evidence if state omitted generics
    if not ordered:
        for item in interactions:
            for d in item.pair:
                cleaned = d.strip().lower()
                if cleaned and cleaned != "unknown" and cleaned not in seen:
                    seen.add(cleaned)
                    ordered.append(cleaned)
        for pair_key in evidence_map:
            if "||" in pair_key:
                for d in pair_key.split("||", 1):
                    cleaned = d.strip().lower()
                    if cleaned and cleaned != "unknown" and cleaned not in seen:
                        seen.add(cleaned)
                        ordered.append(cleaned)

    return sorted(ordered[:MAX_MEDICINES])


def build_pairwise_matrix(
    generics: list[str],
    interactions: list[Interaction],
    evidence_map: dict[str, str],
    coverage_by_pair: dict[tuple[str, str], EvidenceCoverage],
) -> PairwiseMatrix:
    """
    Build a complete non-duplicate pairwise matrix covering every unique
    canonical medicine pair (`n * (n - 1) / 2` entries).
    """
    canonical_meds = _collect_canonical_generics(generics, interactions, evidence_map)
    interaction_by_pair: dict[tuple[str, str], Interaction] = {
        canonical_pair(item.pair[0], item.pair[1]): item for item in interactions
    }

    entries: list[PairwiseMatrixEntry] = []
    for drug_a, drug_b in itertools.combinations(canonical_meds, 2):
        pair_tuple = (drug_a, drug_b)
        inter = interaction_by_pair.get(pair_tuple)
        cov = coverage_by_pair.get(pair_tuple)
        cov_status: EvidenceCoverageStatus = cov.status if cov is not None else "unavailable"

        if inter is not None:
            has_interaction: bool | None = (
                None
                if inter.severity == "unknown"
                else (inter.severity != "none")
            )
            entries.append(
                PairwiseMatrixEntry(
                    pair=pair_tuple,
                    status=inter.status,
                    severity=inter.severity,
                    confidence=inter.confidence,
                    needsReview=inter.needsReview,
                    evidenceCoverage=cov_status,
                    hasInteraction=has_interaction,
                )
            )
        else:
            entries.append(
                PairwiseMatrixEntry(
                    pair=pair_tuple,
                    status="INSUFFICIENT_OR_CONFLICTING",
                    severity="unknown",
                    confidence="low",
                    needsReview=True,
                    evidenceCoverage="unavailable",
                    hasInteraction=None,
                )
            )

    return PairwiseMatrix(
        medicines=canonical_meds,
        totalPairs=len(entries),
        pairs=entries,
    )


# ---------------------------------------------------------------------------
# Feature 4: Explainability dashboard support
# ---------------------------------------------------------------------------


def classify_agreement(
    model_votes: list[ModelVote],
    has_evidence: bool,
) -> tuple[AgreementStatus, bool]:
    """
    Classify inter-model agreement among RESPONDING models only, without
    counting unavailable/failed models as agreement or proof.

    Returns:
        (agreement_status, has_disagreement)
    """
    responding_votes = [v for v in model_votes if getattr(v, "available", True) is not False]
    if not has_evidence or not responding_votes:
        return "insufficient", False

    severities = [v.severity for v in responding_votes]
    non_unknown = [s for s in severities if s != "unknown"]
    has_disagreement = len(set(severities)) > 1

    if len(non_unknown) < 2:
        return "insufficient", has_disagreement

    top_count = Counter(non_unknown).most_common(1)[0][1]
    if len(non_unknown) == len(severities) and top_count == len(severities):
        return "unanimous", False
    if top_count >= 2:
        return "majority", True
    return "disagreement", True


def _trim_evidence_preview(evidence_text: Any) -> str:
    """Return a clean trimmed preview of actual retrieved evidence, or '' if none."""
    if not has_usable_evidence(evidence_text):
        return ""
    cleaned = str(evidence_text).strip()
    if len(cleaned) <= MAX_EVIDENCE_PREVIEW_CHARS:
        return cleaned
    return cleaned[:MAX_EVIDENCE_PREVIEW_CHARS].rsplit(" ", 1)[0] + "..."


def build_explainability_items(
    interactions: list[Interaction],
    evidence_by_pair: dict[tuple[str, str], str],
    coverage_by_pair: dict[tuple[str, str], EvidenceCoverage],
    evidence_meta_by_pair: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> list[ExplainabilityItem]:
    """Build structured explainability objects aligned 1-to-1 with `interactions`."""
    items: list[ExplainabilityItem] = []
    for inter in interactions:
        pair_tuple = canonical_pair(inter.pair[0], inter.pair[1])
        ev_text = evidence_by_pair.get(pair_tuple, "")
        pair_meta = (evidence_meta_by_pair or {}).get(pair_tuple)
        has_interaction_ev = (
            bool(pair_meta.get("has_interaction_evidence"))
            if isinstance(pair_meta, dict) and "has_interaction_evidence" in pair_meta
            else has_usable_evidence(ev_text)
        )
        coverage = coverage_by_pair.get(pair_tuple) or assess_evidence_coverage(
            pair_tuple[0], pair_tuple[1], ev_text, pair_meta=pair_meta
        )
        agreement_status, has_disagreement = classify_agreement(
            inter.modelVotes, has_interaction_ev and bool(inter.modelVotes)
        )
        quote_verified = is_quote_verified(inter.evidenceQuote, ev_text)

        items.append(
            ExplainabilityItem(
                pair=inter.pair,
                status=inter.status,
                consensusSeverity=inter.severity,
                confidence=inter.confidence,
                needsReview=inter.needsReview,
                agreementStatus=agreement_status,
                hasDisagreement=has_disagreement,
                evidenceCoverage=coverage,
                evidenceQuote=inter.evidenceQuote if quote_verified else "",
                evidenceQuoteVerified=quote_verified,
                supportingEvidencePreview=_trim_evidence_preview(ev_text),
                modelVotes=list(inter.modelVotes),
                citations=list(inter.citations),
                respondingModels=inter.respondingModels,
                unavailableModels=inter.unavailableModels,
                disclaimer=EXPLAINABILITY_DISCLAIMER,
            )
        )
    return items
