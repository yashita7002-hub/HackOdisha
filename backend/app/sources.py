"""
Pluggable structured pairwise drug-drug interaction (DDI) sources for MediCheck.

Design & Licensing Policy:
- Primary evidence comes from structured pairwise DDI sources behind a clean
  `PairwiseInteractionSource` interface; openFDA drug-label sections serve as
  secondary evidence (and primary fallback when no local structured dataset is
  installed).
- DrugBank is intentionally NOT used because its license is restrictive for
  unlicensed redistribution/API access.
- DDInter (`DDInterCSVSource`) is supported when the user places official
  DDInter CSV files (`ddinter*.csv`) in `backend/app/data/` (or `DDINTER_DATA_DIR`).
  DDInter data is licensed under Creative Commons Attribution-NonCommercial-
  ShareAlike 4.0 International (CC BY-NC-SA 4.0) — non-commercial use only.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from app.schemas import Severity

_DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"

_DDINTER_LEVEL_MAP: dict[str, Severity] = {
    "major": "severe",
    "severe": "severe",
    "high": "severe",
    "moderate": "moderate",
    "medium": "moderate",
    "minor": "minor",
    "mild": "minor",
    "low": "minor",
    "none": "none",
    "unknown": "unknown",
}


@dataclass(frozen=True)
class StructuredInteractionHit:
    """Single cited interaction record from a structured pairwise source."""

    source: str
    severity: Severity
    snippet: str
    section: str = "Structured Pairwise DDI"
    citation: str = ""


@dataclass
class PairwiseSourceResult:
    """Result of querying one structured pairwise source for a drug pair."""

    source_name: str
    checked: bool
    hits: list[StructuredInteractionHit] = field(default_factory=list)
    error: str | None = None


@runtime_checkable
class PairwiseInteractionSource(Protocol):
    """Clean pluggable interface for structured pairwise DDI sources."""

    name: str
    license_info: str

    def is_available(self) -> bool:
        """Return True if this structured source is configured/available."""
        ...

    def lookup_pair(
        self,
        drug_a: str,
        drug_b: str,
        profile_a: dict[str, Any] | None = None,
        profile_b: dict[str, Any] | None = None,
    ) -> PairwiseSourceResult:
        """Look up a single drug pair in this structured source."""
        ...


class DDInterCSVSource:
    """
    Structured pairwise source backed by official DDInter CSV downloads
    (e.g., `ddinter_downloads_code_*.csv`).

    License: CC BY-NC-SA 4.0 (Non-Commercial, Share-Alike).
    Downloadable from https://ddinter.scbdd.com/download/
    """

    name = "DDInter"
    license_info = "CC BY-NC-SA 4.0 (Non-Commercial)"

    def __init__(self, data_dir: Path | None = None) -> None:
        self._explicit_dir = data_dir
        self._loaded = False
        self._index: dict[tuple[str, str], list[StructuredInteractionHit]] = {}

    def _resolve_dir(self) -> Path:
        if self._explicit_dir is not None:
            return self._explicit_dir
        env_dir = os.getenv("DDINTER_DATA_DIR", "").strip()
        return Path(env_dir) if env_dir else _DEFAULT_DATA_DIR

    def _csv_files(self) -> list[Path]:
        directory = self._resolve_dir()
        if not directory.exists() or not directory.is_dir():
            return []
        return sorted(directory.glob("ddinter*.csv"))

    def is_available(self) -> bool:
        return bool(self._csv_files())

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        for path in self._csv_files():
            try:
                with path.open("r", encoding="utf-8-sig", newline="") as fh:
                    reader = csv.DictReader(fh)
                    for row in reader:
                        drug_a = str(
                            row.get("Drug_A") or row.get("drug_a") or ""
                        ).strip()
                        drug_b = str(
                            row.get("Drug_B") or row.get("drug_b") or ""
                        ).strip()
                        raw_level = str(
                            row.get("Level") or row.get("level") or row.get("Severity") or "unknown"
                        ).strip()
                        if not drug_a or not drug_b:
                            continue

                        severity = _DDINTER_LEVEL_MAP.get(raw_level.lower(), "unknown")
                        id_a = str(row.get("DDInterID_A") or "").strip()
                        id_b = str(row.get("DDInterID_B") or "").strip()
                        desc = str(
                            row.get("Description")
                            or row.get("Mechanism")
                            or row.get("description")
                            or ""
                        ).strip()

                        id_note = f" [{id_a} / {id_b}]" if (id_a or id_b) else ""
                        if desc:
                            snippet = (
                                f"DDInter{id_note}: {drug_a} + {drug_b} — "
                                f"Level: {raw_level}. {desc}"
                            )
                        else:
                            snippet = (
                                f"DDInter{id_note}: {drug_a} + {drug_b} — "
                                f"Documented interaction severity level: {raw_level}."
                            )

                        key = tuple(sorted((drug_a.lower(), drug_b.lower())))
                        hit = StructuredInteractionHit(
                            source=self.name,
                            severity=severity,
                            snippet=snippet,
                            section="DDInter Pairwise Record",
                            citation=f"DDInter ({self.license_info}) — {raw_level}",
                        )
                        self._index.setdefault(key, []).append(hit)  # type: ignore[arg-type]
            except OSError:
                continue

    def lookup_pair(
        self,
        drug_a: str,
        drug_b: str,
        profile_a: dict[str, Any] | None = None,
        profile_b: dict[str, Any] | None = None,
    ) -> PairwiseSourceResult:
        if not self.is_available():
            return PairwiseSourceResult(source_name=self.name, checked=False, hits=[])

        self._ensure_loaded()
        terms_a = [drug_a.strip().lower()]
        terms_b = [drug_b.strip().lower()]
        if profile_a:
            terms_a.extend(
                str(s).strip().lower()
                for s in (profile_a.get("synonyms") or [])
                if str(s).strip()
            )
        if profile_b:
            terms_b.extend(
                str(s).strip().lower()
                for s in (profile_b.get("synonyms") or [])
                if str(s).strip()
            )

        hits: list[StructuredInteractionHit] = []
        seen_snippets: set[str] = set()
        for ta in terms_a:
            for tb in terms_b:
                if not ta or not tb or ta == tb:
                    continue
                key = tuple(sorted((ta, tb)))
                for hit in self._index.get(key, []):  # type: ignore[arg-type]
                    if hit.snippet not in seen_snippets:
                        seen_snippets.add(hit.snippet)
                        hits.append(hit)

        return PairwiseSourceResult(source_name=self.name, checked=True, hits=hits)


_CUSTOM_SOURCES: list[PairwiseInteractionSource] = []
_DEFAULT_DDINTER_SOURCE = DDInterCSVSource()


def register_structured_source(source: PairwiseInteractionSource) -> None:
    """Register a custom structured pairwise DDI source (useful for plugins or tests)."""
    _CUSTOM_SOURCES.append(source)


def clear_custom_structured_sources() -> None:
    """Remove all dynamically registered structured sources (for test isolation)."""
    _CUSTOM_SOURCES.clear()


def get_active_structured_sources() -> list[PairwiseInteractionSource]:
    """Return all currently available structured pairwise DDI sources."""
    sources: list[PairwiseInteractionSource] = []
    for src in _CUSTOM_SOURCES:
        if src.is_available():
            sources.append(src)
    if _DEFAULT_DDINTER_SOURCE.is_available():
        sources.append(_DEFAULT_DDINTER_SOURCE)
    return sources
