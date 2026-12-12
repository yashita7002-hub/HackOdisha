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
RXNORM_APPROX_URL = "https://rxnav.nlm.nih.gov/REST/approximateTerm.json"
RXNORM_PROPS_URL = "https://rxnav.nlm.nih.gov/REST/rxcui/{rxcui}/properties.json"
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
    """Normalize a single medicine name using brands.json, then RxNorm."""
    cleaned = name.strip().lower()
    if not cleaned:
        return "unknown"

    brands = _load_brands()
    if cleaned in brands:
        return brands[cleaned]

    if cleaned in _load_known_generics():
        return cleaned

    rxnorm_name = _query_rxnorm(cleaned)
    if rxnorm_name:
        return rxnorm_name

    return "unknown"


def normalize_medicines(raw_medicines: list[str]) -> list[dict[str, Any]]:
    """
    Normalize a list of raw medicine names for `graph.py`'s `normalize_node`.

    Returns a list of `{"input": raw, "generic": generic_or_list}` dicts.
    """
    results: list[dict[str, Any]] = []
    for raw in raw_medicines:
        if not isinstance(raw, str) or not raw.strip():
            continue
        cleaned_input = raw.strip()
        generic = normalize_one(cleaned_input)
        results.append({"input": cleaned_input, "generic": generic})
    return results
