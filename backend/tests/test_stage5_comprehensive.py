"""
Stage 5 Comprehensive Offline Test Suite for MediCheck.

Uses Python's built-in `unittest` (no extra dependencies) and deterministic
mocked LLMs / in-memory ASGI transport so tests run completely offline without
making external API calls or exposing credentials.

Run from `medicheck/backend/`:
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx

import app.main as main_mod
from app.duplicates import detect_duplicate_ingredients
from app.evidence import NO_EVIDENCE_SENTINEL, fetch_evidence, get_evidence
from app.graph import (
    SELECTED_MODELS,
    build_graph,
    get_integration_status,
    parse_batched_model_response,
)
from app.insights import (
    assess_evidence_coverage,
    build_explainability_items,
    build_pairwise_matrix,
    classify_agreement,
    is_quote_verified,
    summarize_evidence_coverage,
)
from app.monitoring import PerformanceMonitor
from app.normalize import normalize_medicines, normalize_one
from app.schemas import (
    CheckResponse,
    Interaction,
    ModelVote,
    PerformanceMetricsResponse,
)


class TestNormalizationAndDuplicates(unittest.TestCase):
    """Feature 1 & Member 3 normalization tests (offline)."""

    def test_indian_brands_generics_combos_and_unknowns(self) -> None:
        with patch("app.normalize._query_rxnorm", return_value=None):
            self.assertEqual(normalize_one("Dolo"), "paracetamol")
            self.assertEqual(normalize_one("Crocin"), "paracetamol")
            self.assertEqual(normalize_one("Ecosprin"), "aspirin")
            self.assertEqual(normalize_one("Warf"), "warfarin")
            self.assertEqual(normalize_one("Omez"), "omeprazole")
            self.assertEqual(normalize_one("Combiflam"), ["ibuprofen", "paracetamol"])
            self.assertEqual(normalize_one("Augmentin"), ["amoxicillin", "clavulanate"])

            # Direct generic inputs resolve locally without RxNorm
            for generic in ("warfarin", "Aspirin", "ibuprofen", "paracetamol", "clopidogrel"):
                self.assertEqual(normalize_one(generic), generic.lower())

            self.assertEqual(normalize_one("UnknownBrandXYZ"), "unknown")

    def test_duplicate_active_ingredients_two_and_three_medicines(self) -> None:
        with patch("app.normalize._query_rxnorm", return_value=None):
            # Two brands sharing paracetamol (single + combo)
            norm2 = normalize_medicines(["Dolo", "Combiflam"])
            dups2 = detect_duplicate_ingredients(norm2)
            self.assertEqual(len(dups2), 1)
            self.assertEqual(dups2[0].ingredient, "paracetamol")
            self.assertEqual(dups2[0].sources, ["Dolo", "Combiflam"])
            self.assertTrue(dups2[0].needsReview)
            self.assertIn("overdose", dups2[0].warning.lower())

            # Three medicines sharing paracetamol
            norm3 = normalize_medicines(["Dolo", "Crocin", "Combiflam"])
            dups3 = detect_duplicate_ingredients(norm3)
            self.assertEqual(len(dups3), 1)
            self.assertEqual(dups3[0].ingredient, "paracetamol")
            self.assertEqual(dups3[0].sources, ["Dolo", "Crocin", "Combiflam"])

    def test_unknown_and_similar_brand_names_not_falsely_flagged(self) -> None:
        with patch("app.normalize._query_rxnorm", return_value=None):
            # Two unknown medicines must NEVER be flagged as duplicates
            norm_unknown = normalize_medicines(["FakeDrugA", "FakeDrugB"])
            self.assertEqual(detect_duplicate_ingredients(norm_unknown), [])

            # Similar brand prefixes with different verified generics (Mox vs Montair)
            # or verified brand vs similar-prefix unknown (Pan vs PanFake99)
            norm_similar = normalize_medicines(["Mox", "Montair", "Pan", "PanFake99"])
            self.assertEqual(detect_duplicate_ingredients(norm_similar), [])

    def test_repeated_ingredient_within_single_medicine_deduplicated(self) -> None:
        # Even if a single entry repeats an ingredient, 1 medicine != duplicate across 2+ medicines
        single = [{"input": "WeirdCombo", "generic": ["paracetamol", "paracetamol"]}]
        self.assertEqual(detect_duplicate_ingredients(single), [])


class TestEvidenceCoverageAndGrounding(unittest.TestCase):
    """Feature 2: Evidence coverage indicator & quote grounding tests."""

    def test_available_partial_missing_and_empty_evidence(self) -> None:
        # Both labels present (from real cached aspirin__warfarin.txt)
        wa_text = get_evidence("aspirin", "warfarin")
        cov_avail = assess_evidence_coverage("aspirin", "warfarin", wa_text)
        self.assertEqual(cov_avail.status, "available")
        self.assertEqual(set(cov_avail.sourcesWithEvidence), {"aspirin", "warfarin"})
        self.assertIn("distinct from clinical confidence", cov_avail.note.lower())

        # Partial evidence: only one drug label section present (real cached paracetamol__warfarin.txt)
        pw_text = get_evidence("paracetamol", "warfarin")
        cov_partial = assess_evidence_coverage("paracetamol", "warfarin", pw_text)
        self.assertEqual(cov_partial.status, "partial")
        self.assertEqual(len(cov_partial.sourcesWithEvidence), 1)

        # Both labels retrieved with no cross-mention -> available ("none" interaction evidence)
        ap_text = get_evidence("aspirin", "paracetamol")
        self.assertNotEqual(ap_text, NO_EVIDENCE_SENTINEL)
        cov_ap = assess_evidence_coverage("aspirin", "paracetamol", ap_text)
        self.assertEqual(cov_ap.status, "available")
        self.assertEqual(set(cov_ap.sourcesWithEvidence), {"aspirin", "paracetamol"})

        # Missing evidence sentinel (unknown / unretrieved drug)
        missing_text = get_evidence("aspirin", "unknown")
        self.assertEqual(missing_text, NO_EVIDENCE_SENTINEL)
        cov_missing = assess_evidence_coverage("aspirin", "unknown", missing_text)
        self.assertEqual(cov_missing.status, "unavailable")
        self.assertEqual(cov_missing.sourcesWithEvidence, [])
        self.assertIn("absence of evidence does not mean absence of interaction", cov_missing.note.lower())

        # Empty / None / whitespace evidence
        for bad in ("", "   ", None):
            cov_bad = assess_evidence_coverage("aspirin", "warfarin", bad)
            self.assertEqual(cov_bad.status, "unavailable")

        summary = summarize_evidence_coverage([cov_avail, cov_partial, cov_missing])
        self.assertEqual(summary.totalPairs, 3)
        self.assertEqual(summary.availablePairs, 1)
        self.assertEqual(summary.partialPairs, 1)
        self.assertEqual(summary.unavailablePairs, 1)
        self.assertEqual(summary.overallStatus, "partial")

    def test_quote_grounding_verification(self) -> None:
        ev = "Because bleeding risk is increased when these drugs are used concomitantly with warfarin."
        self.assertTrue(is_quote_verified("bleeding risk is increased when these drugs are used", ev))
        self.assertTrue(is_quote_verified('“bleeding risk is increased”', ev))
        self.assertFalse(is_quote_verified("Fabricated warning sentence not in label.", ev))
        self.assertFalse(is_quote_verified("short", ev))
        self.assertFalse(is_quote_verified("bleeding risk is increased", ""))


class TestPairwiseMatrix(unittest.TestCase):
    """Feature 3: Pairwise interaction matrix tests."""

    def _assert_matrix_for_n(self, generics: list[str]) -> None:
        ev_map = fetch_evidence(generics)
        cov_by_pair = {}
        interactions = []
        for pair_key, ev_text in ev_map.items():
            a, b = pair_key.split("||", 1)
            cov = assess_evidence_coverage(a, b, ev_text)
            cov_by_pair[(a, b)] = cov
            sev = "moderate" if cov.status != "unavailable" else "unknown"
            interactions.append(
                Interaction(
                    pair=(a, b),
                    severity=sev,
                    confidence="medium" if sev != "unknown" else "low",
                    needsReview=True,
                    explanation="Test explanation.",
                    advice="Consult a doctor.",
                    evidenceQuote="",
                    modelVotes=[],
                    evidenceCoverage=cov,
                )
            )

        matrix = build_pairwise_matrix(generics, interactions, ev_map, cov_by_pair)
        n = len(matrix.medicines)
        expected_pairs = n * (n - 1) // 2
        self.assertEqual(matrix.totalPairs, expected_pairs)
        self.assertEqual(len(matrix.pairs), expected_pairs)

        # Ensure no duplicates and no reversed pair entries
        seen_pairs: set[tuple[str, str]] = set()
        for entry in matrix.pairs:
            self.assertLess(entry.pair[0], entry.pair[1])
            self.assertNotIn(entry.pair, seen_pairs)
            seen_pairs.add(entry.pair)
            if entry.severity == "unknown":
                self.assertIsNone(entry.hasInteraction)
                self.assertTrue(entry.needsReview)

    def test_two_three_and_six_medicines_matrix_counts(self) -> None:
        self._assert_matrix_for_n(["aspirin", "warfarin"])  # 1 pair
        self._assert_matrix_for_n(["aspirin", "warfarin", "paracetamol"])  # 3 pairs
        self._assert_matrix_for_n(
            ["aspirin", "warfarin", "ibuprofen", "paracetamol", "clopidogrel", "omeprazole"]
        )  # 15 pairs


class TestExplainabilityDashboard(unittest.TestCase):
    """Feature 4: Explainability dashboard support tests."""

    def test_agreement_classifications(self) -> None:
        v_unanimous = [
            ModelVote(model=m, severity="severe", reasoning="Label warns.") for m in SELECTED_MODELS
        ]
        self.assertEqual(classify_agreement(v_unanimous, True), ("unanimous", False))

        v_majority = [
            ModelVote(model=SELECTED_MODELS[0], severity="moderate", reasoning="Mod."),
            ModelVote(model=SELECTED_MODELS[1], severity="severe", reasoning="Sev."),
            ModelVote(model=SELECTED_MODELS[2], severity="moderate", reasoning="Mod."),
        ]
        self.assertEqual(classify_agreement(v_majority, True), ("majority", True))

        v_three_way = [
            ModelVote(model=SELECTED_MODELS[0], severity="minor", reasoning="Min."),
            ModelVote(model=SELECTED_MODELS[1], severity="moderate", reasoning="Mod."),
            ModelVote(model=SELECTED_MODELS[2], severity="severe", reasoning="Sev."),
        ]
        self.assertEqual(classify_agreement(v_three_way, True), ("disagreement", True))

        # Missing / failed model vote (1 unknown, 2 agree)
        v_one_missing = [
            ModelVote(model=SELECTED_MODELS[0], severity="severe", reasoning="Sev."),
            ModelVote(model=SELECTED_MODELS[1], severity="severe", reasoning="Sev."),
            ModelVote(model=SELECTED_MODELS[2], severity="unknown", reasoning="Timeout."),
        ]
        self.assertEqual(classify_agreement(v_one_missing, True), ("majority", True))

        # Insufficient (<2 non-unknown)
        v_two_missing = [
            ModelVote(model=SELECTED_MODELS[0], severity="unknown", reasoning="Timeout."),
            ModelVote(model=SELECTED_MODELS[1], severity="unknown", reasoning="429."),
            ModelVote(model=SELECTED_MODELS[2], severity="moderate", reasoning="Mod."),
        ]
        self.assertEqual(classify_agreement(v_two_missing, True), ("insufficient", True))

        # No evidence -> insufficient without disagreement
        self.assertEqual(classify_agreement(v_unanimous, False), ("insufficient", False))

    def test_failed_quote_verification_clears_quote(self) -> None:
        ev = "[warfarin label]\nBleeding risk is increased when used concomitantly with aspirin."
        cov = assess_evidence_coverage("aspirin", "warfarin", ev)
        inter = Interaction(
            pair=("aspirin", "warfarin"),
            severity="severe",
            confidence="medium",
            needsReview=True,
            explanation="Bleeding risk.",
            advice="Consult doctor.",
            evidenceQuote="Completely fabricated quote not present anywhere.",
            modelVotes=[
                ModelVote(model=m, severity="severe", reasoning="Bleeding risk.")
                for m in SELECTED_MODELS
            ],
            evidenceCoverage=cov,
        )
        items = build_explainability_items(
            [inter], {("aspirin", "warfarin"): ev}, {("aspirin", "warfarin"): cov}
        )
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0].evidenceQuoteVerified)
        self.assertEqual(items[0].evidenceQuote, "")
        self.assertIn("Bleeding risk is increased", items[0].supportingEvidencePreview)


class TestPerformanceMonitoring(unittest.TestCase):
    """Feature 5: Privacy-safe model performance monitoring tests."""

    def test_monitor_tracks_success_timeout_429_invalid_json_and_agreement(self) -> None:
        mon = PerformanceMonitor(known_models=SELECTED_MODELS)
        mon.record_model_call(SELECTED_MODELS[0], status="ok", latency_s=0.45)
        mon.record_model_call(SELECTED_MODELS[0], status="invalid_json", latency_s=0.55)
        mon.record_model_call(SELECTED_MODELS[1], status="error", latency_s=20.0, error_code="timeout")
        mon.record_model_call(SELECTED_MODELS[2], status="error", latency_s=1.2, error_code="rate_limit_429")
        mon.record_model_call(SELECTED_MODELS[2], status="skipped_no_evidence", latency_s=0.0)

        mon.record_pair_agreement("unanimous", has_evidence=True)
        mon.record_pair_agreement("majority", has_evidence=True)
        mon.record_pair_agreement("disagreement", has_evidence=True)
        mon.record_pair_agreement("insufficient", has_evidence=False)  # excluded from evaluated pairs

        snap = mon.snapshot()
        by_model = {m.model: m for m in snap.models}

        m0 = by_model[SELECTED_MODELS[0]]
        self.assertEqual(m0.totalCalls, 2)
        self.assertEqual(m0.successCount, 1)
        self.assertEqual(m0.invalidJsonCount, 1)
        self.assertEqual(m0.successRate, 0.5)
        self.assertEqual(m0.invalidJsonRate, 0.5)
        self.assertEqual(m0.avgLatencyMs, 500.0)

        m1 = by_model[SELECTED_MODELS[1]]
        self.assertEqual(m1.timeoutCount, 1)
        self.assertEqual(m1.timeoutRate, 1.0)

        m2 = by_model[SELECTED_MODELS[2]]
        self.assertEqual(m2.rateLimitCount, 1)
        self.assertEqual(m2.rateLimitRate, 1.0)
        self.assertEqual(m2.skippedNoEvidenceCount, 1)
        self.assertEqual(m2.totalCalls, 1)

        self.assertEqual(snap.agreement.totalEvaluatedPairs, 3)
        self.assertEqual(snap.agreement.unanimousCount, 1)
        self.assertEqual(snap.agreement.majorityCount, 1)
        self.assertEqual(snap.agreement.disagreementCount, 1)
        self.assertAlmostEqual(snap.agreement.agreementRate, 1 / 3, places=3)
        self.assertAlmostEqual(snap.agreement.disagreementRate, 2 / 3, places=3)
        self.assertIn("not proof of medical correctness", snap.agreement.note.lower())


class TestFullPipelineAndFastAPI(unittest.TestCase):
    """End-to-end offline pipeline, partial failure, privacy, and FastAPI endpoint tests."""

    def test_module_discovery_and_json_parsing_regression(self) -> None:
        self.assertEqual(
            get_integration_status(),
            {"normalize": True, "evidence": True, "prompt": True, "consensus": True},
        )
        votes, ok, _ = parse_batched_model_response(
            'Here:\n```json\n{"Warfarin || Aspirin": {"severity": "severe", "reasoning": "Risk."}}\n```',
            ["aspirin||warfarin"],
        )
        self.assertTrue(ok)
        self.assertEqual(votes["aspirin||warfarin"]["severity"], "severe")

    def test_parallel_partial_failures_monitoring_privacy_and_api_endpoints(self) -> None:
        isolated_monitor = PerformanceMonitor(known_models=SELECTED_MODELS)
        wa_quote = (
            "Because bleeding risk is increased when these drugs are used "
            "concomitantly with warfarin, closely monitor patients receiving any such drug with warfarin."
        )

        class MixedBehaviorLLM:
            def __init__(self, model_id: str) -> None:
                self.model_id = model_id

            def _build_reply(self, messages):
                # Model 0: valid clean JSON with grounded quote
                if self.model_id == SELECTED_MODELS[0]:
                    body = {
                        "aspirin||warfarin": {
                            "severity": "severe",
                            "explanation": "Bleeding risk is elevated.",
                            "advice": "Consult a doctor.",
                            "evidenceQuote": wa_quote,
                            "reasoning": "Warfarin label lists aspirin bleeding risk.",
                        },
                        "ibuprofen||warfarin": {
                            "severity": "severe",
                            "explanation": "NSAID increases bleeding risk.",
                            "advice": "Consult a doctor.",
                            "evidenceQuote": "Stomach bleeding warning: This product contains an NSAID, which may cause severe stomach bleeding.",
                            "reasoning": "NSAID + warfarin bleeding risk.",
                        },
                        "aspirin||ibuprofen": {
                            "severity": "moderate",
                            "explanation": "Dual NSAID risk.",
                            "advice": "Consult pharmacist.",
                            "evidenceQuote": "Stomach bleeding warning",
                            "reasoning": "Overlapping NSAID effects.",
                        },
                        "paracetamol||warfarin": {
                            "severity": "minor",
                            "explanation": "Consult doctor when taking warfarin.",
                            "advice": "Ask pharmacist.",
                            "evidenceQuote": "Ask a doctor or pharmacist before use if you are taking the blood thinning drug warfarin",
                            "reasoning": "Precaution on label.",
                        },
                    }
                    return SimpleNamespace(content=json.dumps(body))
                # Model 1: returns invalid JSON on first scenario or timeout depending on mode
                if self.model_id == SELECTED_MODELS[1]:
                    return SimpleNamespace(content="{broken json!!!")
                # Model 2: simulates HTTP 429 capacity error
                raise RuntimeError("Error code: 429 - model temporarily at capacity")

            def invoke(self, messages):
                time.sleep(0.15)
                return self._build_reply(messages)

            async def ainvoke(self, messages):
                await asyncio.sleep(0.15)
                return self._build_reply(messages)

        test_graph = build_graph(
            llm_factory=lambda mid: MixedBehaviorLLM(mid),
            monitor=isolated_monitor,
            max_attempts=1,
            retry_base_delay=0.0,
        )

        # 1. Sync full pipeline with Dolo + Combiflam (duplicate paracetamol!) + Ecosprin + Warf
        with patch("app.normalize._query_rxnorm", return_value=None):
            t0 = time.perf_counter()
            state = test_graph.invoke(
                {"medicines": ["Dolo", "Combiflam", "Ecosprin", "Warf"], "language": "en", "votes": []}
            )
            elapsed = time.perf_counter() - t0

        self.assertLess(elapsed, 0.42, f"Expected parallel overlap (<0.42s), got {elapsed:.3f}s")
        resp = CheckResponse.model_validate(state["result"])

        # Feature 1: Duplicate paracetamol detected across Dolo + Combiflam
        self.assertEqual(len(resp.duplicateIngredients), 1)
        self.assertEqual(resp.duplicateIngredients[0].ingredient, "paracetamol")
        self.assertEqual(resp.duplicateIngredients[0].sources, ["Dolo", "Combiflam"])

        # Feature 2: Evidence coverage summary
        self.assertIsNotNone(resp.evidenceCoverageSummary)
        self.assertEqual(resp.evidenceCoverageSummary.totalPairs, 6)
        self.assertEqual(resp.evidenceCoverageSummary.availablePairs, 6)
        self.assertEqual(resp.evidenceCoverageSummary.unavailablePairs, 0)

        # Feature 3: Pairwise matrix covers all 4*3/2 = 6 unique pairs
        self.assertIsNotNone(resp.pairwiseMatrix)
        self.assertEqual(resp.pairwiseMatrix.totalPairs, 6)
        self.assertEqual(len(resp.pairwiseMatrix.pairs), 6)

        # Feature 4: Explainability items aligned with interactions + quote verified
        self.assertEqual(len(resp.explainability), 6)
        wa_exp = next(e for e in resp.explainability if set(e.pair) == {"aspirin", "warfarin"})
        self.assertEqual(wa_exp.consensusSeverity, "severe")  # safety bias: 1 severe + 2 unknown -> severe
        self.assertTrue(wa_exp.evidenceQuoteVerified)
        self.assertTrue(wa_exp.needsReview)

        # Feature 5: Privacy-safe monitoring verified (no medicine names, no API key!)
        snap = isolated_monitor.snapshot()
        snap_json = json.dumps(snap.model_dump())
        for forbidden in ("warfarin", "aspirin", "paracetamol", "Dolo", "Combiflam", "Ecosprin"):
            self.assertNotIn(forbidden.lower(), snap_json.lower())
        secret = os.getenv("FEATHERLESS_API_KEY", "").strip()
        if secret:
            self.assertNotIn(secret, snap_json)

        by_m = {m.model: m for m in snap.models}
        self.assertEqual(by_m[SELECTED_MODELS[0]].successCount, 1)
        self.assertEqual(by_m[SELECTED_MODELS[1]].invalidJsonCount, 1)
        self.assertEqual(by_m[SELECTED_MODELS[2]].rateLimitCount, 1)

        # 2. FastAPI endpoint tests (GET /health, GET /api/metrics, POST /api/check edge cases)
        async def _run_api_checks() -> None:
            transport = httpx.ASGITransport(app=main_mod.app)
            with (
                patch.object(main_mod, "graph", test_graph),
                patch.object(main_mod, "performance_monitor", isolated_monitor),
                patch("app.normalize._query_rxnorm", return_value=None),
            ):
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                    # GET /health
                    h = await client.get("/health")
                    self.assertEqual(h.status_code, 200)
                    self.assertEqual(h.json()["status"], "ok")
                    if secret:
                        self.assertNotIn(secret, h.text)

                    # GET /api/metrics
                    m_resp = await client.get("/api/metrics")
                    self.assertEqual(m_resp.status_code, 200)
                    PerformanceMetricsResponse.model_validate(m_resp.json())
                    self.assertNotIn("warfarin", m_resp.text.lower())
                    if secret:
                        self.assertNotIn(secret, m_resp.text)

                    # Empty & invalid payloads -> 422
                    self.assertEqual((await client.post("/api/check", json={"medicines": []})).status_code, 422)
                    self.assertEqual(
                        (await client.post("/api/check", json={"medicines": ["warfarin", "   "]})).status_code,
                        422,
                    )

                    # 7 medicines -> 422
                    seven = await client.post(
                        "/api/check",
                        json={"medicines": ["a", "b", "c", "d", "e", "f", "g"]},
                    )
                    self.assertEqual(seven.status_code, 422)

                    # Single medicine -> 200 valid CheckResponse, 0 pairs
                    single = await client.post("/api/check", json={"medicines": ["Warf"]})
                    self.assertEqual(single.status_code, 200)
                    single_parsed = CheckResponse.model_validate(single.json())
                    self.assertEqual(single_parsed.interactions, [])
                    self.assertEqual(single_parsed.pairwiseMatrix.totalPairs, 0)

                    # Maximum 6 medicines -> 200 valid CheckResponse, 15 matrix pairs
                    six = await client.post(
                        "/api/check",
                        json={
                            "medicines": [
                                "Ecosprin",
                                "Warf",
                                "Brufen",
                                "Dolo",
                                "Clopitab",
                                "Omez",
                            ]
                        },
                    )
                    self.assertEqual(six.status_code, 200)
                    six_parsed = CheckResponse.model_validate(six.json())
                    self.assertEqual(six_parsed.pairwiseMatrix.totalPairs, 15)
                    self.assertEqual(len(six_parsed.pairwiseMatrix.pairs), 15)

        asyncio.run(_run_api_checks())

    def test_timeout_isolation_and_async_parallel_overlap(self) -> None:
        mon = PerformanceMonitor(known_models=SELECTED_MODELS)

        class TimeoutLLM:
            def __init__(self, model_id: str) -> None:
                self.model_id = model_id

            async def ainvoke(self, messages):
                await asyncio.sleep(0.15)
                if self.model_id == SELECTED_MODELS[0]:
                    raise TimeoutError("Request timed out after 20s")
                return SimpleNamespace(
                    content=json.dumps(
                        {
                            "aspirin||warfarin": {
                                "severity": "severe",
                                "explanation": "Bleeding risk.",
                                "advice": "Consult a doctor.",
                                "evidenceQuote": "Because bleeding risk is increased when these drugs are used concomitantly with warfarin",
                                "reasoning": "Label cites bleeding risk.",
                            }
                        }
                    )
                )

        g = build_graph(
            llm_factory=lambda mid: TimeoutLLM(mid),
            monitor=mon,
            max_attempts=1,
            retry_base_delay=0.0,
        )

        async def _run() -> None:
            t0 = time.perf_counter()
            with patch("app.normalize._query_rxnorm", return_value=None):
                state = await g.ainvoke(
                    {"medicines": ["Ecosprin", "Warf"], "language": "en", "votes": []}
                )
            elapsed = time.perf_counter() - t0
            self.assertLess(elapsed, 0.42, f"Async nodes did not overlap: {elapsed:.3f}s")
            parsed = CheckResponse.model_validate(state["result"])
            self.assertEqual(parsed.interactions[0].severity, "severe")
            self.assertEqual(parsed.interactions[0].confidence, "medium")  # 2/3 agree, 1 timed out
            self.assertTrue(parsed.interactions[0].needsReview)

            snap = mon.snapshot()
            by_m = {m.model: m for m in snap.models}
            self.assertEqual(by_m[SELECTED_MODELS[0]].timeoutCount, 1)
            self.assertEqual(by_m[SELECTED_MODELS[1]].successCount, 1)
            self.assertEqual(by_m[SELECTED_MODELS[2]].successCount, 1)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main(verbosity=2)
