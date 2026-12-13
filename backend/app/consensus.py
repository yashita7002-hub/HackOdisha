"""
Multi-model consensus, status classification, safety bias, and grounding verification (Member 4).

Distinct statuses:
- DOCUMENTED: actual interaction evidence found and assessed (`minor`, `moderate`, `severe`).
- NO_DOCUMENTED_INTERACTION: labels for BOTH drugs were retrieved and searched
  bidirectionally (names, synonyms/brands, pharmacologic classes) with no mention found.
- NOT_CHECKED: retrieval or all model calls failed (network error, HTTP 429, timeout).
- INSUFFICIENT_OR_CONFLICTING: partial evidence, or unresolvable source/model conflict.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from app.schemas import (
    CheckResponse,
    Confidence,
    EvidenceCitation,
    Interaction,
    InteractionStatus,
    ModelVote,
    Severity,
)

SEVERITY_RANK: dict[Severity, int] = {
    "unknown": -1,
    "none": 0,
    "minor": 1,
    "moderate": 2,
    "severe": 3,
}

STATUS_SORT_RANK: dict[InteractionStatus, int] = {
    "DOCUMENTED": 3,
    "INSUFFICIENT_OR_CONFLICTING": 2,
    "NOT_CHECKED": 1,
    "NO_DOCUMENTED_INTERACTION": 0,
}

SAFE_DEFAULT_ADVICE = (
    "Consult a doctor or pharmacist and verify this medicine combination "
    "against a trusted drug-interaction reference."
)

NO_DOCUMENTED_ADVICE = (
    "No interaction was documented in the sources checked, though absence of evidence "
    "is not proof of safety. Confirm with a pharmacist if you have new symptoms or other conditions."
)

DISCLAIMER = (
    "MediCheck provides decision support only and is not medical advice. "
    "Absence of evidence is not evidence of absence. Always consult a qualified doctor or pharmacist."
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


def _is_negative_label_summary(evidence_text: str) -> bool:
    low = evidence_text.lower()
    return "no interaction or warning mentioning" in low


def _build_citations(
    pair_meta: dict[str, Any] | None,
    evidence_text: str,
    grounded_quote: str,
) -> list[EvidenceCitation]:
    citations: list[EvidenceCitation] = []
    if isinstance(pair_meta, dict):
        for raw_cit in pair_meta.get("citations") or []:
            if not isinstance(raw_cit, dict):
                continue
            snippet = str(raw_cit.get("snippet") or "").strip()
            if not snippet:
                continue
            citations.append(
                EvidenceCitation(
                    source=str(raw_cit.get("source") or "Drug source"),
                    section=str(raw_cit.get("section") or "label"),
                    snippet=snippet,
                    verified=_is_quote_grounded(snippet, evidence_text),
                )
            )
    if not citations and grounded_quote:
        citations.append(
            EvidenceCitation(
                source="openFDA Drug Label",
                section="drug_interactions",
                snippet=grounded_quote,
                verified=True,
            )
        )
    return citations


def _resolve_no_evidence_pair(
    status_hint: str,
    pair_meta: dict[str, Any] | None,
) -> tuple[InteractionStatus, Severity, Confidence, bool, str, str, str]:
    """Handle pairs skipped from LLM voting because no interaction evidence was found."""
    failed_drugs = list((pair_meta or {}).get("retrieval_failed_drugs") or [])
    if status_hint == "NOT_CHECKED" or failed_drugs:
        detail = (
            f" Label retrieval failed for: {', '.join(failed_drugs)}."
            if failed_drugs
            else ""
        )
        return (
            "NOT_CHECKED",
            "unknown",
            "low",
            True,
            f"We couldn't check this pair.{detail}",
            SAFE_DEFAULT_ADVICE,
            "",
        )

    if status_hint == "NO_DOCUMENTED_INTERACTION":
        return (
            "NO_DOCUMENTED_INTERACTION",
            "none",
            "medium",
            False,
            "No interaction documented in the sources checked. This is not proof of safety.",
            NO_DOCUMENTED_ADVICE,
            "",
        )

    return (
        "INSUFFICIENT_OR_CONFLICTING",
        "unknown",
        "low",
        True,
        "Insufficient drug-label evidence was retrieved for both medicines; interaction status remains unknown and needs pharmacist review.",
        SAFE_DEFAULT_ADVICE,
        "",
    )


def _resolve_pair_consensus(
    pair_entries: list[dict[str, Any]],
    evidence_text: str,
    pair_meta: dict[str, Any] | None = None,
) -> tuple[
    InteractionStatus,
    Severity,
    Confidence,
    bool,
    str,
    str,
    str,
    int,
    int,
]:
    """
    Compute `(status, severity, confidence, needs_review, explanation, advice,
    evidence_quote, responding_count, unavailable_count)` from responding models
    and retrieved evidence metadata.
    """
    has_interaction_evidence = (
        bool(pair_meta.get("has_interaction_evidence"))
        if isinstance(pair_meta, dict) and "has_interaction_evidence" in pair_meta
        else (_has_usable_evidence(evidence_text) and not _is_negative_label_summary(evidence_text))
    )

    if not has_interaction_evidence:
        status_hint = str((pair_meta or {}).get("status_hint") or "")
        if not status_hint:
            if _has_usable_evidence(evidence_text) and _is_negative_label_summary(evidence_text):
                status_hint = "NO_DOCUMENTED_INTERACTION"
            else:
                status_hint = "INSUFFICIENT_OR_CONFLICTING"
        status, sev, conf, review, expl, adv, quote = _resolve_no_evidence_pair(
            status_hint, pair_meta
        )
        return status, sev, conf, review, expl, adv, quote, 0, 0

    responding_entries = [
        e for e in pair_entries if e.get("available", True) is not False
    ]
    unavailable_count = len(pair_entries) - len(responding_entries)
    responding_count = len(responding_entries)

    if responding_count == 0:
        return (
            "NOT_CHECKED",
            "unknown",
            "low",
            True,
            "We couldn't check this pair. All verification models were unavailable.",
            SAFE_DEFAULT_ADVICE,
            "",
            0,
            unavailable_count,
        )

    structured_hits = list((pair_meta or {}).get("structured_hits") or [])
    evidence_has_documented_interaction = bool(structured_hits) or any(
        _coerce_severity(e.get("severity")) in ("minor", "moderate", "severe")
        and _is_quote_grounded(str(e.get("evidenceQuote") or ""), evidence_text)
        for e in responding_entries
    )

    # Safety rule: a model "none" vote without a supporting snippet must never
    # lower the severity of a pair that has a documented interaction in evidence.
    effective_entries: list[dict[str, Any]] = []
    ignored_ungrounded_none = False
    for e in responding_entries:
        sev = _coerce_severity(e.get("severity"))
        q = str(e.get("evidenceQuote") or "").strip()
        if (
            sev == "none"
            and evidence_has_documented_interaction
            and not _is_quote_grounded(q, evidence_text)
        ):
            ignored_ungrounded_none = True
            continue
        effective_entries.append(e)

    if not effective_entries and structured_hits:
        # Structured source documented an interaction while responding models only
        # returned ungrounded "none" votes -> fall back to structured source severity.
        top_struct = max(
            structured_hits,
            key=lambda h: SEVERITY_RANK.get(
                getattr(h, "severity", None)
                or (h.get("severity") if isinstance(h, dict) else "unknown"),
                -1,
            ),
        )
        struct_sev = _coerce_severity(
            getattr(top_struct, "severity", None)
            or (top_struct.get("severity") if isinstance(top_struct, dict) else "unknown")
        )
        struct_snip = str(
            getattr(top_struct, "snippet", None)
            or (top_struct.get("snippet") if isinstance(top_struct, dict) else "")
        ).strip()
        return (
            "DOCUMENTED" if struct_sev in ("minor", "moderate", "severe") else "INSUFFICIENT_OR_CONFLICTING",
            struct_sev,
            "low",
            True,
            f"Structured interaction source documented a {struct_sev} interaction; model responses conflicted without supporting citations.",
            SAFE_DEFAULT_ADVICE,
            struct_snip,
            responding_count,
            unavailable_count,
        )

    severities: list[Severity] = [_coerce_severity(e.get("severity")) for e in effective_entries]
    non_unknown = [s for s in severities if s != "unknown"]

    if not non_unknown:
        return (
            "INSUFFICIENT_OR_CONFLICTING",
            "unknown",
            "low",
            True,
            "Responding models could not determine a clear interaction from the retrieved evidence; needs pharmacist review.",
            SAFE_DEFAULT_ADVICE,
            "",
            responding_count,
            unavailable_count,
        )

    counts = Counter(non_unknown)
    most_common_sev, top_count = counts.most_common(1)[0]
    max_sev = max(non_unknown, key=lambda s: SEVERITY_RANK[s])

    # Collect grounded quote early so consensus & confidence can weigh citation quality
    matching_for_max = [
        e for e in effective_entries if _coerce_severity(e.get("severity")) == max_sev
    ]
    any_grounded_quote = ""
    for e in matching_for_max + effective_entries:
        q = str(e.get("evidenceQuote") or "").strip()
        if _is_quote_grounded(q, evidence_text):
            any_grounded_quote = q
            break

    if len(non_unknown) == 1 and not any_grounded_quote and not structured_hits and max_sev != "severe":
        return (
            "INSUFFICIENT_OR_CONFLICTING",
            "unknown",
            "low",
            True,
            "Insufficient model agreement without a verified verbatim citation; needs pharmacist review.",
            SAFE_DEFAULT_ADVICE,
            "",
            responding_count,
            unavailable_count,
        )

    has_unknown_from_responder = len(non_unknown) < len(effective_entries)
    conflict_flag = ignored_ungrounded_none or has_unknown_from_responder

    if len(non_unknown) >= 2 and top_count == len(non_unknown):
        final_severity: Severity = most_common_sev
        # Confidence comes from evidence quality + agreement among RESPONDING models
        if unavailable_count == 0 and not conflict_flag and (any_grounded_quote or structured_hits or final_severity == "none"):
            confidence: Confidence = "high"
            needs_review = final_severity == "severe"
        else:
            confidence = "medium"
            needs_review = (
                (final_severity == "severe")
                or (unavailable_count > 0)
                or conflict_flag
            )
    elif top_count >= 2:
        if SEVERITY_RANK[max_sev] > SEVERITY_RANK[most_common_sev]:
            final_severity = max_sev
            confidence = "medium"
            needs_review = True
        else:
            final_severity = most_common_sev
            confidence = "medium"
            needs_review = (final_severity == "severe") or conflict_flag or (unavailable_count > 0)
    else:
        # No majority (e.g. 3-way disagreement or single responder)
        if not any_grounded_quote and not structured_hits and max_sev != "severe":
            return (
                "INSUFFICIENT_OR_CONFLICTING",
                "unknown",
                "low",
                True,
                "Sources or models conflicted without a verified citation; needs pharmacist review.",
                SAFE_DEFAULT_ADVICE,
                "",
                responding_count,
                unavailable_count,
            )
        final_severity = max_sev
        confidence = "low"
        needs_review = True

    matching = [e for e in effective_entries if _coerce_severity(e.get("severity")) == final_severity]
    candidates = matching or effective_entries

    explanation = next(
        (str(e.get("explanation")).strip() for e in candidates if str(e.get("explanation") or "").strip()),
        "Potential interaction noted in retrieved evidence; review details with a pharmacist.",
    )
    advice = next(
        (str(e.get("advice")).strip() for e in candidates if str(e.get("advice") or "").strip()),
        SAFE_DEFAULT_ADVICE,
    )

    grounded_quote = ""
    quote_search_order = list(candidates) + [e for e in effective_entries if e not in candidates]
    for e in quote_search_order:
        q = str(e.get("evidenceQuote") or "").strip()
        if _is_quote_grounded(q, evidence_text):
            grounded_quote = q
            break

    if not grounded_quote and structured_hits:
        first_hit = structured_hits[0]
        cand_snip = str(
            getattr(first_hit, "snippet", None)
            or (first_hit.get("snippet") if isinstance(first_hit, dict) else "")
        ).strip()
        if _is_quote_grounded(cand_snip, evidence_text):
            grounded_quote = cand_snip

    if not grounded_quote and final_severity != "none":
        if confidence == "high":
            confidence = "medium"
        needs_review = True

    if final_severity == "none":
        status: InteractionStatus = "NO_DOCUMENTED_INTERACTION"
        if confidence == "high":
            confidence = "medium"
    elif final_severity == "unknown":
        status = "INSUFFICIENT_OR_CONFLICTING"
        confidence = "low"
        needs_review = True
    else:
        status = "DOCUMENTED"

    return (
        status,
        final_severity,
        confidence,
        needs_review,
        explanation,
        advice,
        grounded_quote,
        responding_count,
        unavailable_count,
    )


def build_consensus(state: dict[str, Any]) -> dict[str, Any]:
    """
    LangGraph `consensus_node` implementation.
    Expects `state` with `normalized_medicines`, `evidence`, optional `evidence_meta`, and `votes`.
    Returns `{"result": CheckResponse(...).model_dump()}`.
    """
    normalized_medicines = list(state.get("normalized_medicines") or [])
    evidence_map: dict[str, str] = state.get("evidence") or {}
    evidence_meta: dict[str, dict[str, Any]] = state.get("evidence_meta") or {}
    vote_records: list[dict[str, Any]] = list(state.get("votes") or [])

    interactions: list[Interaction] = []
    for pair_key, evidence_text in evidence_map.items():
        drug_a, drug_b = _parse_pair_key(pair_key)
        pair_meta = evidence_meta.get(pair_key)

        pair_entries: list[dict[str, Any]] = []
        model_votes: list[ModelVote] = []

        has_interaction_evidence = (
            bool(pair_meta.get("has_interaction_evidence"))
            if isinstance(pair_meta, dict) and "has_interaction_evidence" in pair_meta
            else (_has_usable_evidence(evidence_text) and not _is_negative_label_summary(evidence_text))
        )

        if has_interaction_evidence:
            for rec in vote_records:
                model_name = str(rec.get("model", "unknown-model"))
                pair_entry = (rec.get("pairs") or {}).get(pair_key)
                if isinstance(pair_entry, dict):
                    is_avail = pair_entry.get("available", True) is not False
                    vote_sev = _coerce_severity(pair_entry.get("severity"))
                    vote_reasoning = str(
                        pair_entry.get("reasoning") or "No reasoning returned by model."
                    )
                    vote_err = pair_entry.get("error")
                    pair_entries.append(pair_entry)
                else:
                    is_avail = rec.get("status") not in ("error", "invalid_json")
                    vote_sev = "unknown"
                    vote_reasoning = (
                        str(rec.get("error") or "Model unavailable for this pair.")
                        if not is_avail
                        else "Model did not return a vote for this pair."
                    )
                    vote_err = rec.get("error") if not is_avail else None
                    pair_entries.append(
                        {"severity": "unknown", "available": is_avail, "error": vote_err}
                    )

                model_votes.append(
                    ModelVote(
                        model=model_name,
                        severity=vote_sev,
                        reasoning=vote_reasoning,
                        available=is_avail,
                        error=str(vote_err) if vote_err else None,
                    )
                )

        (
            status,
            final_severity,
            confidence,
            needs_review,
            explanation,
            advice,
            evidence_quote,
            responding_count,
            unavailable_count,
        ) = _resolve_pair_consensus(pair_entries, evidence_text, pair_meta=pair_meta)

        citations = _build_citations(pair_meta, evidence_text, evidence_quote)

        interactions.append(
            Interaction(
                pair=(drug_a, drug_b),
                status=status,
                severity=final_severity,
                confidence=confidence,
                needsReview=needs_review,
                explanation=explanation,
                advice=advice,
                evidenceQuote=evidence_quote,
                modelVotes=model_votes,
                citations=citations,
                respondingModels=responding_count,
                unavailableModels=unavailable_count,
            )
        )

    # Sort by severity descending, then status rank
    interactions.sort(
        key=lambda item: (SEVERITY_RANK[item.severity], STATUS_SORT_RANK[item.status]),
        reverse=True,
    )

    response = CheckResponse(
        medicines=normalized_medicines,
        interactions=interactions,
    )
    return {"result": response.model_dump()}
