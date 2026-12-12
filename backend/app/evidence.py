"""
Drug-label and structured DDI evidence retrieval for MediCheck (Member 3).

Key behaviors:
- Queries pluggable primary structured pairwise sources (`app.sources`) first,
  then searches openFDA Drug Label API (`drug_interactions` preferred, plus
  `contraindications`, `boxed_warning`, `warnings_and_cautions`, `warnings`,
  `precautions`) as secondary evidence.
- Fetches each unique drug's label ONCE per run (and caches valid responses on
  disk in `app/cache/labels/`); never re-fetches per pair and never caches
  failed HTTP requests or stale "no evidence" pair sentinels.
- Searches bidirectionally across canonical generic name, synonyms/brand names,
  and pharmacologic classes from `app.normalize.get_drug_profile` and openFDA
  `pharm_class_epc`/`pharm_class_moa` metadata.
- Logs, per pair, which label sections were searched and which terms matched or
  did not match.
"""

from __future__ import annotations

import itertools
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.normalize import get_drug_profile
from app.sources import (
    PairwiseSourceResult,
    StructuredInteractionHit,
    get_active_structured_sources,
)

logger = logging.getLogger("medicheck.evidence")

OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"
HTTP_TIMEOUT_SECONDS = 10.0
MAX_EVIDENCE_CHARS = 4000
MAX_PAIR_GENERICS = 6
NO_EVIDENCE_SENTINEL = "no label evidence found"
PAIR_KEY_SEPARATOR = "||"

_CACHE_DIR = Path(__file__).resolve().parent / "cache"
_LABELS_CACHE_DIR = _CACHE_DIR / "labels"
_PAIRS_CACHE_DIR = _CACHE_DIR / "pairs"

LABEL_SECTIONS: tuple[str, ...] = (
    "drug_interactions",
    "contraindications",
    "boxed_warning",
    "warnings_and_cautions",
    "warnings",
    "precautions",
)

# Short uppercase acronyms should match case-sensitively to avoid noise; longer
# terms match case-insensitively with word boundaries.
_CASE_SENSITIVE_SHORT_TERMS: set[str] = {"PPI", "PPIs", "ARB", "ARBs"}


@dataclass
class DrugLabelRecord:
    """Cached structured openFDA label data for a single generic drug."""

    drug: str
    sections: dict[str, list[str]] = field(default_factory=dict)
    fetch_ok: bool = True
    openfda_classes: list[str] = field(default_factory=list)
    openfda_brands: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def has_text(self) -> bool:
        return any(bool(paras) for paras in self.sections.values())

    @property
    def ordered_paragraphs(self) -> list[tuple[str, str]]:
        """Yield `(section_name, paragraph)` in preferred section order."""
        out: list[tuple[str, str]] = []
        seen_sections: set[str] = set()
        for sec in LABEL_SECTIONS:
            if sec in self.sections:
                seen_sections.add(sec)
                for p in self.sections[sec]:
                    out.append((sec, p))
        for sec, paras in self.sections.items():
            if sec not in seen_sections:
                for p in paras:
                    out.append((sec, p))
        return out


@dataclass
class PairEvidenceRecord:
    """Complete retrieval, search audit, and citation record for one drug pair."""

    pair_key: str
    drug_a: str
    drug_b: str
    evidence_text: str
    has_interaction_evidence: bool
    status_hint: str  # "HAS_EVIDENCE" | "NO_DOCUMENTED_INTERACTION" | "NOT_CHECKED" | "INSUFFICIENT_OR_CONFLICTING"
    label_retrieved_a: bool
    label_retrieved_b: bool
    fetch_ok_a: bool
    fetch_ok_b: bool
    matched_in_a: bool
    matched_in_b: bool
    structured_hits: list[StructuredInteractionHit] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    sections_searched: list[str] = field(default_factory=list)
    terms_searched: list[str] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    unmatched_terms: list[str] = field(default_factory=list)
    retrieval_failed_drugs: list[str] = field(default_factory=list)


def _safe_filename(name: str) -> str:
    """Convert a drug name into a filesystem-safe lowercase identifier."""
    return re.sub(r"[^a-z0-9_-]+", "_", name.strip().lower()).strip("_") or "unknown"


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = str(item).strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            out.append(cleaned)
    return out


def _get_aliases(drug: str) -> list[str]:
    """Return search aliases (canonical + US/INN synonyms) for openFDA queries."""
    profile = get_drug_profile(drug, allow_network=False)
    synonyms = [s.lower() for s in profile.get("synonyms") or []]
    cleaned = drug.strip().lower()
    if cleaned and cleaned not in synonyms:
        synonyms.insert(0, cleaned)
    # Prioritize canonical & USAN names (e.g. acetaminophen for US openFDA)
    if cleaned == "paracetamol" and "acetaminophen" in synonyms:
        synonyms = ["acetaminophen", "paracetamol"] + [
            s for s in synonyms if s not in ("acetaminophen", "paracetamol")
        ]
    return synonyms[:4] if synonyms else [cleaned]


def _build_search_terms(
    drug: str,
    profile: dict[str, Any],
    label_rec: DrugLabelRecord | None = None,
) -> list[str]:
    """Combine canonical generic, synonyms/brands, and pharmacologic classes."""
    terms: list[str] = [drug.strip().lower()]
    terms.extend(profile.get("synonyms") or [])
    terms.extend(profile.get("classes") or [])
    if label_rec is not None:
        terms.extend(label_rec.openfda_classes)
        terms.extend(label_rec.openfda_brands)
    # Filter out single/2-char noisy tokens unless explicit known acronym
    filtered = [
        t
        for t in _dedupe_preserve(terms)
        if len(t) >= 3 or t in _CASE_SENSITIVE_SHORT_TERMS
    ]
    return filtered


def _pick_best_single_ingredient_label(results: list[dict], alias: str) -> dict:
    """
    Prefer a single-ingredient Rx label that contains `drug_interactions` and rich
    safety sections over terse OTC Drug Facts or combination product labels.
    """
    alias_lower = alias.strip().lower()
    best_item: dict = {}
    best_score = -1

    for item in results:
        openfda = item.get("openfda") or {}
        generic_names = openfda.get("generic_name") or []
        is_single = False
        exact_single = False
        if len(generic_names) == 1:
            g = str(generic_names[0]).strip().lower()
            is_single = " and " not in g and "," not in g
            exact_single = g == alias_lower or alias_lower in g

        has_interactions = bool(item.get("drug_interactions"))
        has_warnings = bool(
            item.get("warnings_and_cautions") or item.get("warnings")
        )
        total_len = sum(
            len(str(s))
            for sec in LABEL_SECTIONS
            for s in (item.get(sec) or [])
        )

        score = 0
        if exact_single:
            score += 2000
        elif is_single:
            score += 1000
        if has_interactions:
            score += 500
        if has_warnings:
            score += 100
        score += min(total_len // 200, 200)

        if score > best_score:
            best_score = score
            best_item = item

    return best_item or (results[0] if results else {})


def _parse_cached_label_data(drug: str, raw: Any) -> DrugLabelRecord | None:
    """Parse either new structured dict cache or legacy list[str] cache."""
    if isinstance(raw, dict) and isinstance(raw.get("sections"), dict):
        sections = {
            str(k): [str(p).strip() for p in v if str(p).strip()]
            for k, v in raw["sections"].items()
            if isinstance(v, list)
        }
        return DrugLabelRecord(
            drug=drug,
            sections=sections,
            fetch_ok=True,
            openfda_classes=[str(x) for x in (raw.get("openfda_classes") or [])],
            openfda_brands=[str(x) for x in (raw.get("openfda_brands") or [])],
        )
    if isinstance(raw, list):
        paras = [str(x).strip() for x in raw if str(x).strip()]
        sections = {"general": paras} if paras else {}
        return DrugLabelRecord(drug=drug, sections=sections, fetch_ok=True)
    return None


def _fetch_drug_label(drug: str) -> DrugLabelRecord:
    """
    Fetch structured label sections for a single generic drug.
    Reads/writes `app/cache/labels/{drug}.json`. Never caches failed HTTP calls.
    """
    cleaned = drug.strip().lower()
    if not cleaned or cleaned == "unknown":
        return DrugLabelRecord(drug=cleaned, sections={}, fetch_ok=True)

    _LABELS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = _LABELS_CACHE_DIR / f"{_safe_filename(cleaned)}.json"

    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            parsed = _parse_cached_label_data(cleaned, cached)
            if parsed is not None:
                return parsed
        except (OSError, ValueError):
            pass

    sections: dict[str, list[str]] = {}
    openfda_classes: list[str] = []
    openfda_brands: list[str] = []
    fetch_ok = False
    last_error: str | None = None

    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
            for alias in _get_aliases(cleaned):
                for search_field in ("openfda.generic_name", "openfda.substance_name"):
                    resp = client.get(
                        OPENFDA_LABEL_URL,
                        params={
                            "search": f'{search_field}:"{alias}"',
                            "limit": 50,
                        },
                    )
                    if resp.status_code == 200:
                        fetch_ok = True
                        results = resp.json().get("results") or []
                        if results:
                            label = _pick_best_single_ingredient_label(results, alias)
                            openfda_meta = label.get("openfda") or {}
                            for cls_field in ("pharm_class_epc", "pharm_class_moa"):
                                for val in openfda_meta.get(cls_field) or []:
                                    clean_cls = (
                                        str(val)
                                        .replace("[EPC]", "")
                                        .replace("[MoA]", "")
                                        .strip()
                                    )
                                    if clean_cls:
                                        openfda_classes.append(clean_cls)
                            for b_val in openfda_meta.get("brand_name") or []:
                                b_clean = str(b_val).strip()
                                if b_clean:
                                    openfda_brands.append(b_clean)

                            for field_name in LABEL_SECTIONS:
                                raw_sections = label.get(field_name) or []
                                field_paras: list[str] = []
                                for sec in raw_sections:
                                    for para in re.split(r"\n+|\r\n+", str(sec)):
                                        text = para.strip()
                                        if text:
                                            field_paras.append(text)
                                if field_paras:
                                    sections[field_name] = field_paras
                        if sections:
                            break
                    elif resp.status_code == 404:
                        fetch_ok = True
                    else:
                        last_error = f"HTTP {resp.status_code}"
                        return DrugLabelRecord(
                            drug=cleaned,
                            sections={},
                            fetch_ok=False,
                            error=last_error,
                        )
                if sections:
                    break
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return DrugLabelRecord(
            drug=cleaned,
            sections={},
            fetch_ok=False,
            error=type(exc).__name__,
        )

    record = DrugLabelRecord(
        drug=cleaned,
        sections=sections,
        fetch_ok=fetch_ok,
        openfda_classes=_dedupe_preserve(openfda_classes),
        openfda_brands=_dedupe_preserve(openfda_brands),
        error=last_error,
    )

    if fetch_ok:
        try:
            payload = {
                "sections": record.sections,
                "openfda_classes": record.openfda_classes,
                "openfda_brands": record.openfda_brands,
            }
            cache_file.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    return record


def _term_pattern(term: str) -> re.Pattern[str]:
    flags = 0 if term in _CASE_SENSITIVE_SHORT_TERMS else re.IGNORECASE
    return re.compile(rf"\b{re.escape(term)}\b", flags)


def _extract_matching_snippets_with_audit(
    label_rec: DrugLabelRecord,
    target_terms: list[str],
    target_aliases: list[str],
) -> tuple[list[tuple[str, str]], list[str], list[str], list[str]]:
    """
    Search `label_rec`'s sections (in preferred order) for any term in `target_terms`.

    Returns:
        (matched_snippets_with_section, sections_searched, matched_terms, unmatched_terms)
    """
    if not label_rec.has_text or not target_terms:
        return [], list(label_rec.sections.keys()), [], list(target_terms)

    compiled: list[tuple[str, re.Pattern[str]]] = [
        (term, _term_pattern(term)) for term in target_terms
    ]
    sections_searched: list[str] = []
    matched_terms_set: set[str] = set()
    snippets: list[tuple[str, str]] = []
    seen_snippets: set[str] = set()

    for section_name, para in label_rec.ordered_paragraphs:
        if section_name not in sections_searched:
            sections_searched.append(section_name)

        para_hits = [term for term, pat in compiled if pat.search(para)]
        if not para_hits:
            continue

        sentences = re.split(r"(?<=[.!?])\s+", para)
        for idx, sent in enumerate(sentences):
            sent_hits = [term for term, pat in compiled if pat.search(sent)]
            if sent_hits:
                matched_terms_set.update(sent_hits)
                start = max(0, idx - 1)
                end = min(len(sentences), idx + 2)
                snippet = " ".join(sentences[start:end]).strip()
                if snippet and snippet not in seen_snippets:
                    seen_snippets.add(snippet)
                    snippets.append((section_name, snippet))

    # Prioritize direct drug-name/alias matches and `drug_interactions` section first
    alias_lower = [a.lower() for a in target_aliases]
    section_priority = {sec: idx for idx, sec in enumerate(LABEL_SECTIONS)}

    def _sort_key(item: tuple[str, str]) -> tuple[int, int]:
        sec, text = item
        low = text.lower()
        has_direct = 0 if any(a in low for a in alias_lower) else 1
        sec_rank = section_priority.get(sec, len(LABEL_SECTIONS))
        return (has_direct, sec_rank)

    snippets.sort(key=_sort_key)

    matched_terms = [t for t in target_terms if t in matched_terms_set]
    unmatched_terms = [t for t in target_terms if t not in matched_terms_set]
    return snippets, sections_searched, matched_terms, unmatched_terms


def _evaluate_pair(
    drug_a: str,
    drug_b: str,
    label_a: DrugLabelRecord,
    label_b: DrugLabelRecord,
    profile_a: dict[str, Any],
    profile_b: dict[str, Any],
) -> PairEvidenceRecord:
    """
    Evaluate one unordered drug pair against pluggable structured sources (primary)
    and cached/fetched openFDA label records (secondary) without performing extra HTTP calls.
    """
    first, second = sorted((drug_a.strip().lower(), drug_b.strip().lower()))
    pair_key = f"{first}{PAIR_KEY_SEPARATOR}{second}"

    if first != drug_a.strip().lower():
        label_a, label_b = label_b, label_a
        profile_a, profile_b = profile_b, profile_a

    # 1. Primary: Pluggable structured pairwise sources (e.g. DDInter CSV)
    structured_hits: list[StructuredInteractionHit] = []
    structured_source_checked = False
    for src in get_active_structured_sources():
        res: PairwiseSourceResult = src.lookup_pair(
            first, second, profile_a=profile_a, profile_b=profile_b
        )
        if res.checked:
            structured_source_checked = True
        structured_hits.extend(res.hits)

    # 2. Secondary: Bidirectional openFDA label section search with name + synonyms + classes
    terms_for_b = _build_search_terms(second, profile_b, label_b)
    terms_for_a = _build_search_terms(first, profile_a, label_a)

    snippets_in_a, secs_a, matched_in_a_terms, unmatched_in_a_terms = (
        _extract_matching_snippets_with_audit(
            label_a, terms_for_b, [second] + (profile_b.get("synonyms") or [])
        )
    )
    snippets_in_b, secs_b, matched_in_b_terms, unmatched_in_b_terms = (
        _extract_matching_snippets_with_audit(
            label_b, terms_for_a, [first] + (profile_a.get("synonyms") or [])
        )
    )

    sections_searched = _dedupe_preserve(
        [f"{first}:{s}" for s in secs_a] + [f"{second}:{s}" for s in secs_b]
    )
    terms_searched = _dedupe_preserve(terms_for_b + terms_for_a)
    matched_terms = _dedupe_preserve(matched_in_a_terms + matched_in_b_terms)
    matched_lower = {t.lower() for t in matched_terms}
    unmatched_terms = [
        t for t in terms_searched if t.lower() not in matched_lower
    ]

    retrieval_failed_drugs: list[str] = []
    if not label_a.fetch_ok:
        retrieval_failed_drugs.append(first)
    if not label_b.fetch_ok:
        retrieval_failed_drugs.append(second)

    citations: list[dict[str, Any]] = []
    evidence_sections: list[str] = []

    if structured_hits:
        struct_lines: list[str] = []
        for hit in structured_hits:
            struct_lines.append(hit.snippet)
            citations.append(
                {
                    "source": hit.source,
                    "section": hit.section,
                    "snippet": hit.snippet,
                    "verified": True,
                }
            )
        evidence_sections.append(
            f"[Structured source: {structured_hits[0].source}]\n"
            + "\n".join(struct_lines)[:1500]
        )

    if snippets_in_a:
        formatted_a = "\n".join(text for _, text in snippets_in_a)[:1800]
        evidence_sections.append(f"[{first} label]\n{formatted_a}")
        for sec, text in snippets_in_a[:4]:
            citations.append(
                {
                    "source": f"openFDA Drug Label ({first})",
                    "section": sec,
                    "snippet": text,
                    "verified": True,
                }
            )

    if snippets_in_b:
        formatted_b = "\n".join(text for _, text in snippets_in_b)[:1800]
        evidence_sections.append(f"[{second} label]\n{formatted_b}")
        for sec, text in snippets_in_b[:4]:
            citations.append(
                {
                    "source": f"openFDA Drug Label ({second})",
                    "section": sec,
                    "snippet": text,
                    "verified": True,
                }
            )

    combined = "\n\n".join(evidence_sections).strip()
    has_interaction_evidence = bool(combined)

    if len(combined) > MAX_EVIDENCE_CHARS:
        combined = combined[:MAX_EVIDENCE_CHARS].rsplit(" ", 1)[0] + "..."

    if has_interaction_evidence:
        status_hint = "HAS_EVIDENCE"
        evidence_text = combined
    else:
        if retrieval_failed_drugs:
            status_hint = "NOT_CHECKED"
            evidence_text = NO_EVIDENCE_SENTINEL
        elif (label_a.fetch_ok and label_a.has_text) and (
            label_b.fetch_ok and label_b.has_text
        ):
            status_hint = "NO_DOCUMENTED_INTERACTION"
            evidence_text = (
                f"[{first} label]\n"
                f"FDA drug-label safety sections retrieved for {first}; "
                f"no interaction or warning mentioning {second} or its drug classes was listed.\n\n"
                f"[{second} label]\n"
                f"FDA drug-label safety sections retrieved for {second}; "
                f"no interaction or warning mentioning {first} or its drug classes was listed."
            )
        else:
            status_hint = "INSUFFICIENT_OR_CONFLICTING"
            evidence_text = NO_EVIDENCE_SENTINEL

    logger.info(
        "pair=%s status_hint=%s sections_searched=%s matched_terms=%s unmatched_terms=%s structured_checked=%s failed_drugs=%s",
        pair_key,
        status_hint,
        sections_searched,
        matched_terms,
        unmatched_terms,
        structured_source_checked,
        retrieval_failed_drugs,
    )

    return PairEvidenceRecord(
        pair_key=pair_key,
        drug_a=first,
        drug_b=second,
        evidence_text=evidence_text,
        has_interaction_evidence=has_interaction_evidence,
        status_hint=status_hint,
        label_retrieved_a=label_a.fetch_ok and label_a.has_text,
        label_retrieved_b=label_b.fetch_ok and label_b.has_text,
        fetch_ok_a=label_a.fetch_ok,
        fetch_ok_b=label_b.fetch_ok,
        matched_in_a=bool(snippets_in_a),
        matched_in_b=bool(snippets_in_b),
        structured_hits=structured_hits,
        citations=citations,
        sections_searched=sections_searched,
        terms_searched=terms_searched,
        matched_terms=matched_terms,
        unmatched_terms=unmatched_terms,
        retrieval_failed_drugs=retrieval_failed_drugs,
    )


def fetch_evidence_bundle(
    generics: list[str],
    *,
    allow_network_profiles: bool = True,
) -> dict[str, PairEvidenceRecord]:
    """
    Fetch drug labels ONCE per unique generic drug, then evaluate all unique pairs
    in memory using structured sources + bidirectional class/synonym label search.
    """
    deduped: list[str] = []
    seen: set[str] = set()
    for g in generics:
        if not isinstance(g, str):
            continue
        cleaned_g = g.strip().lower()
        if not cleaned_g or cleaned_g == "unknown" or cleaned_g in seen:
            continue
        seen.add(cleaned_g)
        deduped.append(cleaned_g)

    cleaned = sorted(deduped[:MAX_PAIR_GENERICS])
    if len(cleaned) < 2:
        return {}

    # Per-run cache: fetch each drug's label & profile EXACTLY ONCE per run
    run_labels: dict[str, DrugLabelRecord] = {}
    run_profiles: dict[str, dict[str, Any]] = {}
    for drug in cleaned:
        run_labels[drug] = _fetch_drug_label(drug)
        run_profiles[drug] = get_drug_profile(
            drug, allow_network=allow_network_profiles
        )

    bundle: dict[str, PairEvidenceRecord] = {}
    for a, b in itertools.combinations(cleaned, 2):
        rec = _evaluate_pair(
            a,
            b,
            run_labels[a],
            run_labels[b],
            run_profiles[a],
            run_profiles[b],
        )
        bundle[rec.pair_key] = rec
    return bundle


def get_evidence(drug_a: str, drug_b: str) -> str:
    """
    Retrieve trimmed drug-label + structured interaction evidence for a single pair.
    Returns `NO_EVIDENCE_SENTINEL` when labels could not be retrieved or matched.
    """
    a = drug_a.strip().lower()
    b = drug_b.strip().lower()
    if not a or not b or a == "unknown" or b == "unknown" or a == b:
        return NO_EVIDENCE_SENTINEL

    first, second = sorted((a, b))
    label_a = _fetch_drug_label(first)
    label_b = _fetch_drug_label(second)
    profile_a = get_drug_profile(first, allow_network=False)
    profile_b = get_drug_profile(second, allow_network=False)
    rec = _evaluate_pair(first, second, label_a, label_b, profile_a, profile_b)
    return rec.evidence_text


def fetch_evidence(generics: list[str]) -> dict[str, str]:
    """
    Fetch evidence text map `{pair_key: text}` for all unique pairs of generics.
    Each drug's label is fetched once per run and reused across all pairs.
    """
    bundle = fetch_evidence_bundle(generics)
    return {pair_key: rec.evidence_text for pair_key, rec in bundle.items()}
