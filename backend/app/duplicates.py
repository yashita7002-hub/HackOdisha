"""
Feature 1: Duplicate active ingredient detection for MediCheck.

Detects when two or more submitted medicines share the same verified generic
active ingredient based strictly on the output of `app.normalize`.

Safety rules:
- Never compare raw brand-name string similarity.
- Exclude `"unknown"` normalization results so unrecognized drugs are never
  falsely grouped as duplicates.
- Deduplicate repeated ingredients within a single medicine entry.
- Provide conservative overdose-risk warnings advising pharmacist/doctor review
  without issuing dose-change or stop instructions.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.schemas import DuplicateIngredientWarning


def detect_duplicate_ingredients(
    normalized_medicines: list[dict[str, Any]],
) -> list[DuplicateIngredientWarning]:
    """
    Identify canonical generic ingredients appearing across >= 2 submitted medicines.

    Args:
        normalized_medicines: Verified normalization records of the form
            `[{"input": "Combiflam", "generic": ["ibuprofen", "paracetamol"]}, ...]`.

    Returns:
        Sorted list of `DuplicateIngredientWarning` objects (empty when no
        verified duplicate active ingredients are found).
    """
    ingredient_sources: dict[str, list[str]] = defaultdict(list)

    for entry in normalized_medicines:
        if not isinstance(entry, dict):
            continue

        raw_input = str(entry.get("input") or "").strip()
        if not raw_input:
            continue

        raw_generic = entry.get("generic")
        if isinstance(raw_generic, list):
            candidates = raw_generic
        elif isinstance(raw_generic, str):
            candidates = [raw_generic]
        else:
            continue

        # Deduplicate repeated ingredients inside the same medicine entry
        unique_in_entry: set[str] = set()
        for item in candidates:
            cleaned = str(item).strip().lower()
            if not cleaned or cleaned == "unknown":
                continue
            unique_in_entry.add(cleaned)

        for ingredient in unique_in_entry:
            ingredient_sources[ingredient].append(raw_input)

    warnings: list[DuplicateIngredientWarning] = []
    for ingredient in sorted(ingredient_sources.keys()):
        sources = ingredient_sources[ingredient]
        if len(sources) < 2:
            continue
        source_list = ", ".join(sources)
        warnings.append(
            DuplicateIngredientWarning(
                ingredient=ingredient,
                sources=sources,
                warning=(
                    f"Multiple submitted medicines ({source_list}) contain the same "
                    f"active ingredient '{ingredient}'. Combining products with "
                    "duplicate active ingredients increases the risk of accidental "
                    "overdose; consult a doctor or pharmacist before taking them together."
                ),
                needsReview=True,
            )
        )

    return warnings
