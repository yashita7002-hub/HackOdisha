"""
Evaluation runner for MediCheck (Member 4).

Runs `eval/cases.json` through the LangGraph pipeline and writes per-model
and consensus accuracy to `eval/results.json` and `frontend/public/results.json`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.graph import graph  # noqa: E402

_EVAL_DIR = Path(__file__).resolve().parent
_CASES_PATH = _EVAL_DIR / "cases.json"
_RESULTS_PATH = _EVAL_DIR / "results.json"
_FRONTEND_RESULTS_PATH = _BACKEND_DIR.parent / "frontend" / "public" / "results.json"


def _compute_metrics(predictions: list[tuple[str, str]]) -> dict[str, float]:
    """Compute accuracy, severeRecall, and falseAlarmRate from (expected, predicted) pairs."""
    total = len(predictions)
    if total == 0:
        return {"accuracy": 0.0, "severeRecall": 0.0, "falseAlarmRate": 0.0}

    correct = sum(1 for exp, pred in predictions if exp == pred)

    severe_cases = [(exp, pred) for exp, pred in predictions if exp == "severe"]
    severe_recall = (
        sum(1 for _, pred in severe_cases if pred == "severe") / len(severe_cases)
        if severe_cases
        else 1.0
    )

    none_cases = [(exp, pred) for exp, pred in predictions if exp == "none"]
    false_alarms = (
        sum(1 for _, pred in none_cases if pred not in ("none", "unknown")) / len(none_cases)
        if none_cases
        else 0.0
    )

    return {
        "accuracy": round(correct / total, 4),
        "severeRecall": round(severe_recall, 4),
        "falseAlarmRate": round(false_alarms, 4),
    }


def main() -> None:
    cases = json.loads(_CASES_PATH.read_text(encoding="utf-8"))
    total = len(cases)
    consensus_preds: list[tuple[str, str]] = []
    model_preds: dict[str, list[tuple[str, str]]] = {}
    details: list[dict] = []

    for idx, case in enumerate(cases, start=1):
        meds = case["medicines"]
        expected = case["expected"]
        print(f"[{idx}/{total}] Running {meds[0]} + {meds[1]} (expected={expected})...")

        state = graph.invoke({"medicines": meds, "language": "en", "votes": []})
        response = state.get("result") or {}
        interactions = response.get("interactions") or []
        if not interactions:
            consensus_preds.append((expected, "unknown"))
            details.append({"medicines": meds, "expected": expected, "consensus": "unknown"})
            continue

        item = interactions[0]
        consensus_sev = item.get("severity", "unknown")
        consensus_preds.append((expected, consensus_sev))

        votes = {}
        for mv in item.get("modelVotes") or []:
            m_name = mv.get("model", "unknown")
            m_sev = mv.get("severity", "unknown")
            votes[m_name] = m_sev
            model_preds.setdefault(m_name, []).append((expected, m_sev))

        details.append(
            {
                "medicines": meds,
                "expected": expected,
                "consensus": consensus_sev,
                "confidence": item.get("confidence"),
                "needsReview": item.get("needsReview"),
                "votes": votes,
            }
        )

    consensus_metrics = _compute_metrics(consensus_preds)
    model_list = [
        {"name": m_name, **_compute_metrics(preds)}
        for m_name, preds in model_preds.items()
    ]

    results = {
        "totalCases": total,
        "models": model_list,
        "consensus": consensus_metrics,
        "details": details,
    }
    _RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")

    if _FRONTEND_RESULTS_PATH.parent.exists():
        frontend_payload = {
            "totalCases": total,
            "models": model_list,
            "consensus": consensus_metrics,
        }
        _FRONTEND_RESULTS_PATH.write_text(
            json.dumps(frontend_payload, indent=2), encoding="utf-8"
        )

    print(f"\nDone. Consensus accuracy: {consensus_metrics['accuracy']:.1%}")
    for m in model_list:
        print(f"  {m['name']}: {m['accuracy']:.1%}")


if __name__ == "__main__":
    main()
