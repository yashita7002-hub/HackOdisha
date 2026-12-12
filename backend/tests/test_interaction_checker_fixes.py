"""
Acceptance & regression test suite for MediCheck drug-interaction checker fixes.

Covers all Step 3 acceptance criteria completely offline (mocking network/LLM calls):
- 6-drug fixture: azithromycin, cetirizine, levothyroxine, metronidazole, pantoprazole, paracetamol
- levothyroxine + pantoprazole returns MODERATE with verbatim PPI snippet
- Pairs with both labels retrieved & searched (names, synonyms, classes) and no match
  return NO_DOCUMENTED_INTERACTION, never UNKNOWN, with zero LLM calls
- Retrieval failures (HTTP 429 / network error) and all-model 429 failures return NOT_CHECKED
- Each drug label (e.g. levothyroxine) is fetched exactly once per run, not per pair
- Exponential backoff retry (max 3 attempts) + exclusion of unavailable model from vote
- Ungrounded model "none" vote cannot lower severity of documented interaction
- Pluggable DDInter CSV structured source integration & citation verification
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx

import app.evidence as evidence_mod
from app.monitoring import PerformanceMonitor
from app.normalize import get_drug_profile
from app.schemas import CheckResponse
from app.sources import (
    DDInterCSVSource,
    clear_custom_structured_sources,
    register_structured_source,
)
from app.graph import SELECTED_MODELS, build_graph


SIX_DRUGS = [
    "azithromycin",
    "cetirizine",
    "levothyroxine",
    "metronidazole",
    "pantoprazole",
    "paracetamol",
]

MOCK_OPENFDA_LABELS: dict[str, dict] = {
    "azithromycin": {
        "openfda": {
            "generic_name": ["AZITHROMYCIN"],
            "brand_name": ["ZITHROMAX"],
            "pharm_class_epc": ["Macrolide Antimicrobial [EPC]"],
        },
        "drug_interactions": [
            "7.2 Warfarin: Spontaneous postmarketing reports suggest concomitant administration may potentiate oral anticoagulants. "
            "7.3 Potential Drug-Drug Interaction with Macrolides: Monitor digoxin, colchicine, or phenytoin."
        ],
        "warnings_and_cautions": [
            "5.4 QT Prolongation: Prolonged cardiac repolarization and QT interval have been seen with macrolides."
        ],
    },
    "cetirizine": {
        "openfda": {
            "generic_name": ["CETIRIZINE HYDROCHLORIDE"],
            "brand_name": ["ZYRTEC"],
            "pharm_class_epc": ["Histamine-1 Receptor Antagonist [EPC]"],
        },
        "drug_interactions": [
            "No clinically significant drug interactions were observed with theophylline, azithromycin, pseudoephedrine, ketoconazole, or erythromycin."
        ],
        "warnings": [
            "Avoid alcoholic drinks, sedatives, and tranquilizers which may increase drowsiness."
        ],
    },
    "levothyroxine": {
        "openfda": {
            "generic_name": ["LEVOTHYROXINE SODIUM"],
            "brand_name": ["SYNTHROID"],
            "pharm_class_epc": ["L-Thyroxine [EPC]"],
        },
        "drug_interactions": [
            "Proton Pump Inhibitors: Gastric acidity is an essential requirement for adequate absorption of levothyroxine. "
            "Sucralfate, antacids and proton pump inhibitors may cause hypochlorhydria, affect intragastric pH, and reduce levothyroxine absorption. "
            "Monitor patients appropriately."
        ],
        "warnings_and_cautions": [
            "Titrate the dose of levothyroxine sodium tablets carefully and monitor TSH levels."
        ],
    },
    "metronidazole": {
        "openfda": {
            "generic_name": ["METRONIDAZOLE"],
            "brand_name": ["FLAGYL"],
            "pharm_class_epc": ["Nitroimidazole Antimicrobial [EPC]"],
        },
        "drug_interactions": [
            "Warfarin: Metronidazole potentiates the anticoagulant effect of warfarin and other oral coumarin anticoagulants. "
            "Disulfiram: Psychotic reactions have been reported. Alcohol: Disulfiram-like reaction may occur."
        ],
        "warnings": [
            "QT prolongation has been reported, particularly with other QT-prolonging drugs."
        ],
    },
    "pantoprazole": {
        "openfda": {
            "generic_name": ["PANTOPRAZOLE SODIUM"],
            "brand_name": ["PROTONIX"],
            "pharm_class_epc": ["Proton Pump Inhibitor [EPC]"],
        },
        "drug_interactions": [
            "Warfarin: Increased INR and prothrombin time. "
            "Methotrexate: Concomitant use of PPIs with methotrexate may elevate serum levels. "
            "Drugs Dependent on Gastric pH for Absorption (e.g., iron salts, ketoconazole, atazanavir)."
        ],
        "warnings_and_cautions": [
            "Long-term PPI therapy may be associated with hypomagnesemia and C. difficile diarrhea."
        ],
    },
    "acetaminophen": {
        "openfda": {
            "generic_name": ["ACETAMINOPHEN"],
            "brand_name": ["TYLENOL"],
        },
        "drug_interactions": [
            "Ask a doctor or pharmacist before use if you are taking the blood thinning drug warfarin."
        ],
        "warnings": [
            "Severe liver damage may occur if you take more than 4,000 mg of acetaminophen in 24 hours."
        ],
    },
}


def _make_mock_httpx_client_factory(
    fetch_counts: dict[str, int],
    fail_drugs: set[str] | None = None,
    fail_status: int = 429,
):
    """Create a mock `httpx.Client` class that records openFDA fetches per drug."""
    fail_set = {d.lower() for d in (fail_drugs or set())}

    class MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):
            search = str((params or {}).get("search") or "")
            # Extract quoted term from openfda.generic_name:"term"
            term = search.split('"')[1].lower() if '"' in search else search.lower()
            fetch_counts[term] = fetch_counts.get(term, 0) + 1

            if term in fail_set:
                return SimpleNamespace(status_code=fail_status, json=lambda: {})

            # Match acetaminophen / paracetamol
            lookup_key = "acetaminophen" if term == "paracetamol" else term
            if lookup_key in MOCK_OPENFDA_LABELS:
                return SimpleNamespace(
                    status_code=200,
                    json=lambda k=lookup_key: {"results": [MOCK_OPENFDA_LABELS[k]]},
                )
            return SimpleNamespace(status_code=404, json=lambda: {"results": []})

    return MockClient


class TestInteractionCheckerFixes(unittest.TestCase):
    def setUp(self) -> None:
        clear_custom_structured_sources()

    def tearDown(self) -> None:
        clear_custom_structured_sources()

    def test_drug_class_normalization_offline_fallback(self) -> None:
        with patch("app.normalize._query_rxclass", return_value=[]):
            panto = get_drug_profile("pantoprazole")
            self.assertIn("proton pump inhibitor", panto["classes"])
            azith = get_drug_profile("azithromycin")
            self.assertIn("macrolide", azith["classes"])
            cet = get_drug_profile("cetirizine")
            self.assertIn("antihistamine", cet["classes"])
            metro = get_drug_profile("metronidazole")
            self.assertIn("nitroimidazole", metro["classes"])
            para = get_drug_profile("paracetamol")
            self.assertIn("acetaminophen", para["synonyms"])

    def test_six_drug_fixture_single_fetch_and_no_llm_for_empty_pairs(self) -> None:
        fetch_counts: dict[str, int] = {}
        llm_calls: list[tuple[str, list[str]]] = []

        class RecordingLLM:
            def __init__(self, model_id: str) -> None:
                self.model_id = model_id

            def invoke(self, messages):
                human_msg = messages[-1].content
                llm_calls.append((self.model_id, [human_msg]))
                # Verify ONLY levothyroxine||pantoprazole (plus azithromycin||cetirizine if cetirizine mentions azithromycin!)
                # Wait: notice MOCK_OPENFDA_LABELS["cetirizine"] explicitly mentions azithromycin ("No clinically significant drug interactions were observed with ... azithromycin")!
                reply = {}
                if "levothyroxine||pantoprazole" in human_msg:
                    reply["levothyroxine||pantoprazole"] = {
                        "severity": "moderate",
                        "explanation": "Proton pump inhibitors like pantoprazole reduce gastric acidity and can decrease levothyroxine absorption.",
                        "advice": "Monitor TSH levels and consult your doctor or pharmacist.",
                        "evidenceQuote": "Sucralfate, antacids and proton pump inhibitors may cause hypochlorhydria, affect intragastric pH, and reduce levothyroxine absorption.",
                        "reasoning": "Levothyroxine label states proton pump inhibitors reduce levothyroxine absorption.",
                    }
                if "azithromycin||cetirizine" in human_msg:
                    reply["azithromycin||cetirizine"] = {
                        "severity": "none",
                        "explanation": "Cetirizine label notes no clinically significant drug interaction was observed with azithromycin.",
                        "advice": "No special interaction precautions documented in label.",
                        "evidenceQuote": "No clinically significant drug interactions were observed with theophylline, azithromycin, pseudoephedrine, ketoconazole, or erythromycin.",
                        "reasoning": "Label explicitly states no clinically significant interaction with azithromycin.",
                    }
                return SimpleNamespace(content=json.dumps(reply))

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            mock_client_cls = _make_mock_httpx_client_factory(fetch_counts)
            mon = PerformanceMonitor(known_models=SELECTED_MODELS)
            g = build_graph(
                llm_factory=lambda mid: RecordingLLM(mid),
                monitor=mon,
                retry_base_delay=0.0,
            )

            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", mock_client_cls),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
                self.assertLogs("medicheck.evidence", level="INFO") as cm_logs,
            ):
                state = g.invoke({"medicines": SIX_DRUGS, "language": "en", "votes": []})

        resp = CheckResponse.model_validate(state["result"])
        self.assertEqual(len(resp.interactions), 15)

        # 1. Levothyroxine label fetched EXACTLY ONCE across all 5 pairs it appears in
        # (1 generic_name query returning 200 -> stops immediately)
        self.assertEqual(fetch_counts.get("levothyroxine", 0), 1)
        self.assertEqual(fetch_counts.get("pantoprazole", 0), 1)
        self.assertEqual(fetch_counts.get("metronidazole", 0), 1)

        # 2. levothyroxine + pantoprazole returns DOCUMENTED / moderate with verbatim PPI quote
        lp = next(i for i in resp.interactions if set(i.pair) == {"levothyroxine", "pantoprazole"})
        self.assertEqual(lp.status, "DOCUMENTED")
        self.assertEqual(lp.severity, "moderate")
        self.assertEqual(lp.confidence, "high")
        self.assertIn("proton pump inhibitors", lp.evidenceQuote.lower())
        lp_exp = next(e for e in resp.explainability if set(e.pair) == {"levothyroxine", "pantoprazole"})
        self.assertTrue(lp_exp.evidenceQuoteVerified)

        # 3. Pairs where both labels were retrieved & searched with no match -> NO_DOCUMENTED_INTERACTION, NOT UNKNOWN
        lm = next(i for i in resp.interactions if set(i.pair) == {"levothyroxine", "metronidazole"})
        self.assertEqual(lm.status, "NO_DOCUMENTED_INTERACTION")
        self.assertEqual(lm.severity, "none")
        self.assertEqual(lm.modelVotes, [])
        self.assertIn("not proof of safety", lm.explanation.lower())

        # 4. No LLM calls were prompted with pairs that had no retrieved interaction evidence
        for _, prompts in llm_calls:
            self.assertNotIn("levothyroxine||metronidazole", prompts[0])
            self.assertNotIn("cetirizine||pantoprazole", prompts[0])

        # 5. Per-pair search audit logged sections & matched/unmatched terms
        log_output = "\n".join(cm_logs.output)
        self.assertIn("levothyroxine||pantoprazole", log_output)
        self.assertIn("sections_searched=", log_output)
        self.assertIn("matched_terms=", log_output)

    def test_zero_llm_calls_when_no_pairs_have_evidence(self) -> None:
        fetch_counts: dict[str, int] = {}
        llm_invocations = 0

        class ShouldNotBeCalledLLM:
            def __init__(self, model_id: str) -> None:
                pass

            def invoke(self, messages):
                nonlocal llm_invocations
                llm_invocations += 1
                raise AssertionError("LLM must NOT be called when no pair has evidence!")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            mock_client_cls = _make_mock_httpx_client_factory(fetch_counts)
            mon = PerformanceMonitor(known_models=SELECTED_MODELS)
            g = build_graph(
                llm_factory=lambda mid: ShouldNotBeCalledLLM(mid),
                monitor=mon,
                retry_base_delay=0.0,
            )

            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", mock_client_cls),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
            ):
                state = g.invoke(
                    {"medicines": ["levothyroxine", "metronidazole", "cetirizine"], "language": "en", "votes": []}
                )

        resp = CheckResponse.model_validate(state["result"])
        self.assertEqual(llm_invocations, 0)
        for inter in resp.interactions:
            self.assertEqual(inter.status, "NO_DOCUMENTED_INTERACTION")
            self.assertEqual(inter.modelVotes, [])

    def test_retrieval_failure_429_returns_not_checked(self) -> None:
        fetch_counts: dict[str, int] = {}
        mock_client_cls = _make_mock_httpx_client_factory(
            fetch_counts, fail_drugs={"metronidazole"}, fail_status=429
        )

        class NeverCalledLLM:
            def __init__(self, model_id: str) -> None:
                pass

            def invoke(self, messages):
                raise AssertionError("LLM should not be called on retrieval failure.")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            mon = PerformanceMonitor(known_models=SELECTED_MODELS)
            g = build_graph(
                llm_factory=lambda mid: NeverCalledLLM(mid),
                monitor=mon,
                retry_base_delay=0.0,
            )

            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", mock_client_cls),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
            ):
                state = g.invoke(
                    {"medicines": ["levothyroxine", "metronidazole"], "language": "en", "votes": []}
                )

        resp = CheckResponse.model_validate(state["result"])
        self.assertEqual(len(resp.interactions), 1)
        inter = resp.interactions[0]
        self.assertEqual(inter.status, "NOT_CHECKED")
        self.assertIn("couldn't check this pair", inter.explanation.lower())
        self.assertNotEqual(inter.status, "NO_DOCUMENTED_INTERACTION")
        self.assertIn("metronidazole", inter.evidenceCoverage.retrievalFailedDrugs)

    def test_model_429_retries_then_excludes_failed_model_and_all_fail_returns_not_checked(self) -> None:
        fetch_counts: dict[str, int] = {}
        mock_client_cls = _make_mock_httpx_client_factory(fetch_counts)
        attempts_by_model: dict[str, int] = {}

        class RetryAndFailLLM:
            def __init__(self, model_id: str) -> None:
                self.model_id = model_id

            def invoke(self, messages):
                attempts_by_model[self.model_id] = attempts_by_model.get(self.model_id, 0) + 1
                # Model 0 (Qwen): always 429 across all 3 attempts -> excluded!
                if self.model_id == SELECTED_MODELS[0]:
                    raise RuntimeError("Error code: 429 - rate limit")
                # Model 1 (Phi): 429 once, succeeds on 2nd attempt!
                if self.model_id == SELECTED_MODELS[1] and attempts_by_model[self.model_id] == 1:
                    raise RuntimeError("Error code: 429 - transient")
                return SimpleNamespace(
                    content=json.dumps(
                        {
                            "levothyroxine||pantoprazole": {
                                "severity": "moderate",
                                "explanation": "PPIs may reduce levothyroxine absorption.",
                                "advice": "Monitor TSH.",
                                "evidenceQuote": "Sucralfate, antacids and proton pump inhibitors may cause hypochlorhydria, affect intragastric pH, and reduce levothyroxine absorption.",
                                "reasoning": "Label cites reduced absorption with PPIs.",
                            }
                        }
                    )
                )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            mon = PerformanceMonitor(known_models=SELECTED_MODELS)
            g = build_graph(
                llm_factory=lambda mid: RetryAndFailLLM(mid),
                monitor=mon,
                max_attempts=3,
                retry_base_delay=0.0,
            )
            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", mock_client_cls),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
            ):
                state = g.invoke(
                    {"medicines": ["levothyroxine", "pantoprazole"], "language": "en", "votes": []}
                )

        # Verify exponential backoff attempted max 3 times for Qwen and 2 times for Phi
        self.assertEqual(attempts_by_model[SELECTED_MODELS[0]], 3)
        self.assertEqual(attempts_by_model[SELECTED_MODELS[1]], 2)
        self.assertEqual(attempts_by_model[SELECTED_MODELS[2]], 1)

        resp = CheckResponse.model_validate(state["result"])
        inter = resp.interactions[0]
        self.assertEqual(inter.status, "DOCUMENTED")
        self.assertEqual(inter.severity, "moderate")
        self.assertEqual(inter.confidence, "medium")
        self.assertEqual(inter.respondingModels, 2)
        self.assertEqual(inter.unavailableModels, 1)
        qwen_vote = next(v for v in inter.modelVotes if v.model == SELECTED_MODELS[0])
        self.assertFalse(qwen_vote.available)

        # Now verify if ALL 3 models fail with 429 -> NOT_CHECKED
        class All429LLM:
            def __init__(self, model_id: str) -> None:
                pass

            def invoke(self, messages):
                raise RuntimeError("Error code: 429 - rate limit")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            g_fail = build_graph(
                llm_factory=lambda mid: All429LLM(mid),
                monitor=PerformanceMonitor(known_models=SELECTED_MODELS),
                max_attempts=3,
                retry_base_delay=0.0,
            )
            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", _make_mock_httpx_client_factory({})),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
            ):
                state_fail = g_fail.invoke(
                    {"medicines": ["levothyroxine", "pantoprazole"], "language": "en", "votes": []}
                )

        resp_fail = CheckResponse.model_validate(state_fail["result"])
        self.assertEqual(resp_fail.interactions[0].status, "NOT_CHECKED")
        self.assertIn("couldn't check this pair", resp_fail.interactions[0].explanation.lower())

    def test_ungrounded_none_vote_cannot_lower_documented_interaction_severity(self) -> None:
        class BiasedNoneLLM:
            def __init__(self, model_id: str) -> None:
                self.model_id = model_id

            def invoke(self, messages):
                # 2 models wrongly claim "none" with NO snippet, 1 model cites the verbatim PPI warning
                if self.model_id == SELECTED_MODELS[2]:
                    return SimpleNamespace(
                        content=json.dumps(
                            {
                                "levothyroxine||pantoprazole": {
                                    "severity": "moderate",
                                    "explanation": "PPIs reduce levothyroxine absorption.",
                                    "advice": "Monitor TSH.",
                                    "evidenceQuote": "Sucralfate, antacids and proton pump inhibitors may cause hypochlorhydria, affect intragastric pH, and reduce levothyroxine absorption.",
                                    "reasoning": "Verbatim label text documents reduced absorption.",
                                }
                            }
                        )
                    )
                return SimpleNamespace(
                    content=json.dumps(
                        {
                            "levothyroxine||pantoprazole": {
                                "severity": "none",
                                "explanation": "No interaction.",
                                "advice": "None.",
                                "evidenceQuote": "",
                                "reasoning": "Did not notice class match.",
                            }
                        }
                    )
                )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            g = build_graph(
                llm_factory=lambda mid: BiasedNoneLLM(mid),
                monitor=PerformanceMonitor(known_models=SELECTED_MODELS),
                retry_base_delay=0.0,
            )
            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", _make_mock_httpx_client_factory({})),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
            ):
                state = g.invoke(
                    {"medicines": ["levothyroxine", "pantoprazole"], "language": "en", "votes": []}
                )

        resp = CheckResponse.model_validate(state["result"])
        inter = resp.interactions[0]
        self.assertEqual(inter.status, "DOCUMENTED")
        self.assertEqual(inter.severity, "moderate")
        self.assertTrue(inter.needsReview)

    def test_pluggable_ddinter_csv_source_flags_azithromycin_metronidazole_only_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            ddinter_dir = tmp_path / "ddinter"
            ddinter_dir.mkdir()
            csv_file = ddinter_dir / "ddinter_downloads_code_J.csv"
            csv_file.write_text(
                "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level,Description\n"
                "DDInter123,Azithromycin,DDInter456,Metronidazole,Moderate,Additive risk of QT interval prolongation.\n",
                encoding="utf-8",
            )

            register_structured_source(DDInterCSVSource(data_dir=ddinter_dir))

            class SummarizeDDInterLLM:
                def __init__(self, model_id: str) -> None:
                    pass

                def invoke(self, messages):
                    return SimpleNamespace(
                        content=json.dumps(
                            {
                                "azithromycin||metronidazole": {
                                    "severity": "moderate",
                                    "explanation": "DDInter documents an additive risk of QT interval prolongation.",
                                    "advice": "Consult a doctor or pharmacist before combining.",
                                    "evidenceQuote": "DDInter [DDInter123 / DDInter456]: Azithromycin + Metronidazole — Level: Moderate. Additive risk of QT interval prolongation.",
                                    "reasoning": "Structured DDInter record reports Moderate QT prolongation risk.",
                                }
                            }
                        )
                    )

            g = build_graph(
                llm_factory=lambda mid: SummarizeDDInterLLM(mid),
                monitor=PerformanceMonitor(known_models=SELECTED_MODELS),
                retry_base_delay=0.0,
            )
            with (
                patch.object(evidence_mod, "_LABELS_CACHE_DIR", tmp_path / "labels"),
                patch.object(evidence_mod, "_PAIRS_CACHE_DIR", tmp_path / "pairs"),
                patch.object(evidence_mod.httpx, "Client", _make_mock_httpx_client_factory({})),
                patch("app.normalize._query_rxnorm", return_value=None),
                patch("app.normalize._query_rxclass", return_value=[]),
            ):
                state = g.invoke(
                    {"medicines": ["azithromycin", "metronidazole"], "language": "en", "votes": []}
                )

            resp = CheckResponse.model_validate(state["result"])
            inter = resp.interactions[0]
            self.assertEqual(inter.status, "DOCUMENTED")
            self.assertEqual(inter.severity, "moderate")
            self.assertTrue(any(c.source == "DDInter" and c.verified for c in inter.citations))
            self.assertTrue(resp.explainability[0].evidenceQuoteVerified)


if __name__ == "__main__":
    unittest.main(verbosity=2)
