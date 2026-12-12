"""
Medicine name normalization for MediCheck (Member 3).

Resolves Indian brand names via local `app/data/brands.json` first,
then falls back to the NLM RxNorm `approximateTerm` API.
Returns `"unknown"` when neither source resolves the medicine.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

_DATA_PATH = Path(__file__).resolve().parent / "data" / "brands.json"
_DRUG_CLASSES_PATH = Path(__file__).resolve().parent / "data" / "drug_classes.json"
RXNORM_APPROX_URL = "https://rxnav.nlm.nih.gov/REST/approximateTerm.json"
RXNORM_PROPS_URL = "https://rxnav.nlm.nih.gov/REST/rxcui/{rxcui}/properties.json"
RXCLASS_BY_NAME_URL = "https://rxnav.nlm.nih.gov/REST/rxclass/class/byDrugName.json"
HTTP_TIMEOUT_SECONDS = 8.0
MIN_RXNORM_SCORE = 5.0


@lru_cache(maxsize=1)
def _load_brands() -> dict[str, str | list[str]]:
    """Load and cache the local brand-to-generic mapping."""
    if not _DATA_PATH.exists():
        return {}
    with _DATA_PATH.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return {str(k).strip().lower(): v for k, v in raw.items()}


@lru_cache(maxsize=1)
def _load_known_generics() -> set[str]:
    """Build the set of canonical generic ingredient names present in brands.json."""
    generics: set[str] = set()
    for val in _load_brands().values():
        if isinstance(val, list):
            for item in val:
                cleaned = str(item).strip().lower()
                if cleaned:
                    generics.add(cleaned)
        elif isinstance(val, str) and val.strip():
            generics.add(val.strip().lower())
    return generics


@lru_cache(maxsize=1)
def _load_drug_classes() -> dict[str, dict[str, Any]]:
    """Load and cache the local drug synonyms and pharmacologic class map."""
    if not _DRUG_CLASSES_PATH.exists():
        return {}
    with _DRUG_CLASSES_PATH.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return {str(k).strip().lower(): v for k, v in raw.items() if isinstance(v, dict)}


@lru_cache(maxsize=1)
def _load_brand_reverse_index() -> dict[str, list[str]]:
    """Map each canonical generic name to all known brand names in brands.json."""
    rev: dict[str, list[str]] = {}
    for brand, target in _load_brands().items():
        if isinstance(target, str):
            gen = target.strip().lower()
            if gen:
                rev.setdefault(gen, []).append(brand)
    return rev


def _dedupe_terms(items: list[str]) -> list[str]:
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


@lru_cache(maxsize=256)
def _query_rxclass(generic: str) -> list[str]:
    """
    Query NLM RxClass API for pharmacologic classes (EPC / ATC / MEDRT) for a generic drug.
    Returns a deduplicated list of class names, or [] on failure/miss.
    """
    cleaned = generic.strip().lower()
    if not cleaned or cleaned == "unknown":
        return []

    classes: list[str] = []
    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
            for rela_source in ("EPC", "ATC"):
                resp = client.get(
                    RXCLASS_BY_NAME_URL,
                    params={"drugName": cleaned, "relaSource": rela_source},
                )
                if resp.status_code != 200:
                    continue
                data = resp.json()
                info_list = (
                    data.get("rxclassDrugInfoList", {}).get("rxclassDrugInfo")
                    if isinstance(data, dict)
                    else None
                )
                if not isinstance(info_list, list):
                    continue
                for entry in info_list:
                    if not isinstance(entry, dict):
                        continue
                    cls_item = entry.get("rxclassMinConceptItem") or {}
                    cls_name = str(cls_item.get("className") or "").strip()
                    # Strip FDA "[EPC]" / "[MoA]" suffixes if present
                    cls_name = cls_name.replace("[EPC]", "").replace("[MoA]", "").strip()
                    if cls_name and len(cls_name) >= 3:
                        classes.append(cls_name)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return []

    return _dedupe_terms(classes)


def get_drug_profile(generic: str, *, allow_network: bool = True) -> dict[str, Any]:
    """
    Return canonical generic name, synonyms/brand names, and pharmacologic classes
    for a normalized generic drug name.
    """
    cleaned = str(generic or "").strip().lower()
    if not cleaned or cleaned == "unknown":
        return {"generic": "unknown", "synonyms": [], "classes": [], "all_terms": []}

    class_map = _load_drug_classes()
    entry = class_map.get(cleaned, {})
    canonical = str(entry.get("canonical") or cleaned).strip().lower()
    if canonical != cleaned and canonical in class_map:
        entry = class_map[canonical]

    synonyms: list[str] = [canonical]
    if cleaned != canonical:
        synonyms.append(cleaned)
    synonyms.extend(str(s) for s in (entry.get("synonyms") or []))
    synonyms.extend(_load_brand_reverse_index().get(canonical, []))
    if cleaned != canonical:
        synonyms.extend(_load_brand_reverse_index().get(cleaned, []))

    classes: list[str] = [str(c) for c in (entry.get("classes") or [])]

    # Query RxClass only when local fallback has no classes (or to enrich unknown classes)
    if allow_network and not classes:
        classes.extend(_query_rxclass(canonical))

    deduped_synonyms = _dedupe_terms(synonyms)
    deduped_classes = _dedupe_terms(classes)
    all_terms = _dedupe_terms(deduped_synonyms + deduped_classes)

    return {
        "generic": canonical,
        "synonyms": deduped_synonyms,
        "classes": deduped_classes,
        "all_terms": all_terms,
    }


@lru_cache(maxsize=256)
def _query_rxnorm(term: str) -> str | None:
    """Query RxNorm approximateTerm API and return the resolved lowercase name, or None."""
    cleaned = term.strip()
    if not cleaned:
        return None

    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
            resp = client.get(
                RXNORM_APPROX_URL,
                params={"term": cleaned, "maxEntries": 1},
            )
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                return None

            approx_group = data.get("approximateGroup")
            if not isinstance(approx_group, dict):
                return None

            candidates = approx_group.get("candidate")
            if not isinstance(candidates, list) or not candidates:
                return None

            top = candidates[0]
            if not isinstance(top, dict):
                return None

            try:
                score = float(top.get("score", 0))
            except (TypeError, ValueError):
                score = 0.0
            if score < MIN_RXNORM_SCORE:
                return None

            # Prefer an RXNORM-sourced name among top-ranked candidates before extra HTTP lookup
            top_rank = str(top.get("rank", "1"))
            ranked_top = [
                c for c in candidates if isinstance(c, dict) and str(c.get("rank", "")) == top_rank
            ] or [top]
            for preferred_source in ("RXNORM", None):
                for cand in ranked_top:
                    if preferred_source and cand.get("source") != preferred_source:
                        continue
                    name = cand.get("name")
                    if isinstance(name, str) and name.strip():
                        return name.strip().lower()

            rxcui = top.get("rxcui")
            if rxcui:
                prop_resp = client.get(
                    RXNORM_PROPS_URL.format(rxcui=quote(str(rxcui)))
                )
                prop_resp.raise_for_status()
                prop_data = prop_resp.json()
                if isinstance(prop_data, dict):
                    props = prop_data.get("properties")
                    if isinstance(props, dict):
                        prop_name = props.get("name")
                        if isinstance(prop_name, str) and prop_name.strip():
                            return prop_name.strip().lower()
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None

    return None


def normalize_one(name: str) -> str | list[str]:
    """Normalize a single medicine name using brands.json, drug_classes.json, then RxNorm."""
    cleaned = name.strip().lower()
    if not cleaned:
        return "unknown"

    brands = _load_brands()
    if cleaned in brands:
        return brands[cleaned]

    if cleaned in _load_known_generics():
        return cleaned

    class_map = _load_drug_classes()
    if cleaned in class_map:
        canonical = str(class_map[cleaned].get("canonical") or cleaned).strip().lower()
        return canonical

    rxnorm_name = _query_rxnorm(cleaned)
    if rxnorm_name:
        return rxnorm_name

    return "unknown"


def normalize_medicines(raw_medicines: list[str]) -> list[dict[str, Any]]:
    """
    Normalize a list of raw medicine names for `graph.py`'s `normalize_node`.

    Returns a list of `{"input": raw, "generic": generic_or_list, "synonyms": ..., "classes": ...}` dicts.
    """
    results: list[dict[str, Any]] = []
    for raw in raw_medicines:
        if not isinstance(raw, str) or not raw.strip():
            continue
        cleaned_input = raw.strip()
        generic = normalize_one(cleaned_input)

        generics_list = generic if isinstance(generic, list) else [generic]
        synonyms: list[str] = []
        classes: list[str] = []
        for g in generics_list:
            if g and g != "unknown":
                profile = get_drug_profile(g, allow_network=False)
                synonyms.extend(profile["synonyms"])
                classes.extend(profile["classes"])

        results.append(
            {
                "input": cleaned_input,
                "generic": generic,
                "synonyms": _dedupe_terms(synonyms),
                "classes": _dedupe_terms(classes),
            }
        )
    return results
