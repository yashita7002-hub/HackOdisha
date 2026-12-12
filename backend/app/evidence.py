"""
Drug-label evidence retrieval for MediCheck (Member 3).

Fetches interaction/warning sections from the openFDA Drug Label API,
extracts sentences mentioning the paired drug (with surrounding context),
caps text length, and caches successful lookups in `app/cache/`.
"""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

import httpx

OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"
HTTP_TIMEOUT_SECONDS = 10.0
MAX_EVIDENCE_CHARS = 4000
MAX_PAIR_GENERICS = 6
NO_EVIDENCE_SENTINEL = "no label evidence found"
PAIR_KEY_SEPARATOR = "||"

_CACHE_DIR = Path(__file__).resolve().parent / "cache"
_LABELS_CACHE_DIR = _CACHE_DIR / "labels"
_PAIRS_CACHE_DIR = _CACHE_DIR / "pairs"

# US FDA labels use USAN/US names (e.g. acetaminophen instead of paracetamol)
DRUG_ALIASES: dict[str, list[str]] = {
    "paracetamol": ["acetaminophen", "paracetamol"],
    "acetaminophen": ["acetaminophen", "paracetamol"],
    "salbutamol": ["albuterol", "salbutamol"],
    "levosalbutamol": ["levalbuterol", "levosalbutamol"],
    "adrenaline": ["epinephrine", "adrenaline"],
    "frusemide": ["furosemide", "frusemide"],
}

# Drug class terms commonly used in FDA drug_interactions / warnings sections
DRUG_CLASSES: dict[str, list[str]] = {
    "ibuprofen": ["NSAID", "NSAIDs", "nonsteroidal anti-inflammatory", "non-steroidal anti-inflammatory"],
    "diclofenac": ["NSAID", "NSAIDs", "nonsteroidal anti-inflammatory", "non-steroidal anti-inflammatory"],
    "aspirin": ["NSAID", "NSAIDs", "salicylate", "antiplatelet", "nonsteroidal anti-inflammatory"],
    "warfarin": ["anticoagulant", "anticoagulants", "coumarin"],
    "clopidogrel": ["antiplatelet", "antiplatelets", "P2Y12"],
    "atorvastatin": ["statin", "statins", "HMG-CoA reductase inhibitor"],
    "omeprazole": ["proton pump inhibitor", "proton pump inhibitors", "PPI", "PPIs"],
    "pantoprazole": ["proton pump inhibitor", "proton pump inhibitors", "PPI", "PPIs"],
    "furosemide": ["diuretic", "diuretics", "loop diuretic"],
    "telmisartan": ["ARB", "ARBs", "angiotensin receptor blocker", "angiotensin II receptor"],
    "amlodipine": ["calcium channel blocker", "calcium channel blockers"],
}

LABEL_SECTIONS: tuple[str, ...] = (
    "drug_interactions",
    "warnings_and_cautions",
    "warnings",
    "precautions",
    "boxed_warning",
)


def _safe_filename(name: str) -> str:
    """Convert a drug name into a filesystem-safe lowercase identifier."""
    return re.sub(r"[^a-z0-9_-]+", "_", name.strip().lower()).strip("_") or "unknown"


def _get_aliases(drug: str) -> list[str]:
    """Return all search/match aliases for a generic drug name."""
    cleaned = drug.strip().lower()
    return DRUG_ALIASES.get(cleaned, [cleaned])


def _get_match_terms(drug: str) -> list[str]:
    """Return drug aliases plus drug-class keywords for snippet matching."""
    cleaned = drug.strip().lower()
    terms = list(_get_aliases(cleaned))
    for cls_term in DRUG_CLASSES.get(cleaned, []):
        if cls_term not in terms:
            terms.append(cls_term)
    return terms


def _pick_single_ingredient_label(results: list[dict], alias: str) -> dict:
    """Prefer a single-ingredient label over a combination product."""
    alias_lower = alias.strip().lower()
    for item in results:
        generic_names = item.get("openfda", {}).get("generic_name") or []
        if len(generic_names) == 1:
            g = str(generic_names[0]).strip().lower()
            if g == alias_lower or (" and " not in g and "," not in g):
                return item
    return results[0] if results else {}


def _fetch_drug_label_paragraphs(drug: str) -> tuple[list[str], bool]:
    """
    Fetch relevant label sections for a single generic drug.
    Returns `(paragraphs, fetch_ok)`. Never caches failed HTTP/network requests.
    """
    cleaned = drug.strip().lower()
    if not cleaned or cleaned == "unknown":
        return [], True

    _LABELS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = _LABELS_CACHE_DIR / f"{_safe_filename(cleaned)}.json"

    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(cached, list):
                return [str(x) for x in cached if str(x).strip()], True
        except (OSError, ValueError):
            pass

    paragraphs: list[str] = []
    fetch_ok = False
    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
            for alias in _get_aliases(cleaned):
                resp = client.get(
                    OPENFDA_LABEL_URL,
                    params={
                        "search": f'openfda.generic_name:"{alias}"',
                        "limit": 50,
                    },
                )
                if resp.status_code == 200:
                    fetch_ok = True
                    results = resp.json().get("results") or []
                    if results:
                        label = _pick_single_ingredient_label(results, alias)
                        for field in LABEL_SECTIONS:
                            raw_sections = label.get(field) or []
                            for section in raw_sections:
                                for para in re.split(r"\n+|\r\n+", str(section)):
                                    text = para.strip()
                                    if text:
                                        paragraphs.append(text)
                        if paragraphs:
                            break
                elif resp.status_code == 404:
                    # 404 means openFDA has no label for this query (not a transient error)
                    fetch_ok = True
                else:
                    # 429 / 5xx: transient failure, do not cache
                    return [], False
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return [], False

    if fetch_ok:
        try:
            cache_file.write_text(
                json.dumps(paragraphs, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    return paragraphs, fetch_ok


def _extract_matching_snippets(paragraphs: list[str], target_drug: str) -> list[str]:
    """
    Extract sentences mentioning `target_drug` (or its aliases) with ±1 sentence
    of surrounding context, so relevant text isn't lost to truncation.
    """
    terms = _get_match_terms(target_drug)
    pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")\b",
        re.IGNORECASE,
    )
    snippets: list[str] = []
    seen: set[str] = set()

    for para in paragraphs:
        if not pattern.search(para):
            continue
        sentences = re.split(r"(?<=[.!?])\s+", para)
        for idx, sent in enumerate(sentences):
            if pattern.search(sent):
                start = max(0, idx - 1)
                end = min(len(sentences), idx + 2)
                snippet = " ".join(sentences[start:end]).strip()
                if snippet and snippet not in seen:
                    seen.add(snippet)
                    snippets.append(snippet)
    return snippets


def get_evidence(drug_a: str, drug_b: str) -> str:
    """
    Retrieve and cache trimmed drug-label interaction evidence for a pair.

    Returns `NO_EVIDENCE_SENTINEL` when no relevant label text is found.
    """
    a = drug_a.strip().lower()
    b = drug_b.strip().lower()
    if not a or not b or a == "unknown" or b == "unknown" or a == b:
        return NO_EVIDENCE_SENTINEL

    first, second = sorted((a, b))
    _PAIRS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pair_cache = _PAIRS_CACHE_DIR / f"{_safe_filename(first)}__{_safe_filename(second)}.txt"

    if pair_cache.exists():
        try:
            cached_text = pair_cache.read_text(encoding="utf-8").strip()
            if cached_text:
                return cached_text
        except OSError:
            pass

    paras_a, ok_a = _fetch_drug_label_paragraphs(first)
    paras_b, ok_b = _fetch_drug_label_paragraphs(second)

    relevant_a = _extract_matching_snippets(paras_a, second)
    relevant_b = _extract_matching_snippets(paras_b, first)

    second_aliases = [a.lower() for a in _get_aliases(second)]
    first_aliases = [a.lower() for a in _get_aliases(first)]
    sections: list[str] = []
    if relevant_a:
        relevant_a.sort(key=lambda s: not any(alias in s.lower() for alias in second_aliases))
        sections.append(f"[{first} label]\n" + "\n".join(relevant_a)[:1900])
    if relevant_b:
        relevant_b.sort(key=lambda s: not any(alias in s.lower() for alias in first_aliases))
        sections.append(f"[{second} label]\n" + "\n".join(relevant_b)[:1900])

    combined = "\n\n".join(sections).strip()
    if not combined:
        result = NO_EVIDENCE_SENTINEL
    elif len(combined) > MAX_EVIDENCE_CHARS:
        result = combined[:MAX_EVIDENCE_CHARS].rsplit(" ", 1)[0] + "..."
    else:
        result = combined

    if ok_a and ok_b:
        try:
            pair_cache.write_text(result, encoding="utf-8")
        except OSError:
            pass

    return result


def fetch_evidence(generics: list[str]) -> dict[str, str]:
    """
    Fetch evidence for all unique pairs of normalized generics.
    Called by `graph.py`'s `evidence_node`.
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
    evidence_map: dict[str, str] = {}
    for a, b in itertools.combinations(cleaned, 2):
        key = f"{a}{PAIR_KEY_SEPARATOR}{b}"
        evidence_map[key] = get_evidence(a, b)
    return evidence_map
