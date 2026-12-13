"""
Feature 5: Privacy-safe model performance and agreement monitoring for MediCheck.

Tracks aggregate operational telemetry per Featherless model:
- Response latency (average / min / max in ms)
- Success and failure counts & rates
- Timeout count & rate
- HTTP 429 rate-limit count & rate
- Invalid JSON count & rate
- Inter-model agreement and disagreement rates

Strict privacy & safety guarantees:
- NEVER stores or logs medicine names, drug pairs, prompt text, evidence text,
  patient inputs, or API keys.
- Completely decoupled from clinical decision logic; agreement rate is strictly
  an operational consistency metric, NOT proof of medical correctness.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from app.schemas import (
    AgreementMonitoringStats,
    AgreementStatus,
    ModelPerformanceStats,
    PerformanceMetricsResponse,
)

AGREEMENT_SAFETY_NOTE = (
    "Agreement rate measures inter-model consistency only and is NOT proof "
    "of medical correctness."
)


@dataclass
class _ModelCounters:
    total_calls: int = 0
    success_count: int = 0
    failure_count: int = 0
    timeout_count: int = 0
    rate_limit_count: int = 0
    invalid_json_count: int = 0
    skipped_no_evidence_count: int = 0
    total_latency_ms: float = 0.0
    min_latency_ms: float | None = None
    max_latency_ms: float | None = None


@dataclass
class _AgreementCounters:
    total_evaluated_pairs: int = 0
    unanimous_count: int = 0
    majority_count: int = 0
    disagreement_count: int = 0
    insufficient_count: int = 0


class PerformanceMonitor:
    """Thread-safe in-memory operational telemetry collector."""

    def __init__(self, known_models: tuple[str, ...] = ()) -> None:
        self._lock = threading.Lock()
        self._known_models: tuple[str, ...] = tuple(known_models)
        self._models: dict[str, _ModelCounters] = {}
        self._agreement = _AgreementCounters()
        self.reset()

    def reset(self) -> None:
        """Reset all counters cleanly (useful for deterministic tests)."""
        with self._lock:
            self._models = {model_id: _ModelCounters() for model_id in self._known_models}
            self._agreement = _AgreementCounters()

    def record_model_call(
        self,
        model_id: str,
        status: str,
        latency_s: float,
        error_code: str | None = None,
    ) -> None:
        """
        Record one model node execution without capturing any medicine or secret data.

        Args:
            model_id: Model identifier (e.g. 'Qwen/Qwen3-4B-Instruct-2507').
            status: One of 'ok', 'invalid_json', 'error', 'skipped_no_evidence'.
            latency_s: Elapsed wall-clock seconds for this call.
            error_code: Optional category ('timeout', 'rate_limit_429', 'auth_error', 'api_error').
        """
        latency_ms = max(0.0, float(latency_s) * 1000.0)
        with self._lock:
            counters = self._models.setdefault(model_id, _ModelCounters())
            if status == "skipped_no_evidence":
                counters.skipped_no_evidence_count += 1
                return

            counters.total_calls += 1
            counters.total_latency_ms += latency_ms
            if counters.min_latency_ms is None or latency_ms < counters.min_latency_ms:
                counters.min_latency_ms = latency_ms
            if counters.max_latency_ms is None or latency_ms > counters.max_latency_ms:
                counters.max_latency_ms = latency_ms

            if status == "ok":
                counters.success_count += 1
            elif status == "invalid_json":
                counters.failure_count += 1
                counters.invalid_json_count += 1
            else:
                counters.failure_count += 1
                if error_code == "timeout":
                    counters.timeout_count += 1
                elif error_code == "rate_limit_429":
                    counters.rate_limit_count += 1

    def record_pair_agreement(
        self,
        agreement_status: AgreementStatus,
        has_evidence: bool,
    ) -> None:
        """Record inter-model agreement outcome for one evidence-backed pair."""
        if not has_evidence:
            return
        with self._lock:
            self._agreement.total_evaluated_pairs += 1
            if agreement_status == "unanimous":
                self._agreement.unanimous_count += 1
            elif agreement_status == "majority":
                self._agreement.majority_count += 1
            elif agreement_status == "disagreement":
                self._agreement.disagreement_count += 1
            else:
                self._agreement.insufficient_count += 1

    def snapshot(self) -> PerformanceMetricsResponse:
        """Return a Pydantic-validated, privacy-safe performance snapshot."""
        with self._lock:
            model_stats: list[ModelPerformanceStats] = []
            for model_id, c in self._models.items():
                denom = c.total_calls
                model_stats.append(
                    ModelPerformanceStats(
                        model=model_id,
                        totalCalls=denom,
                        successCount=c.success_count,
                        failureCount=c.failure_count,
                        timeoutCount=c.timeout_count,
                        rateLimitCount=c.rate_limit_count,
                        invalidJsonCount=c.invalid_json_count,
                        skippedNoEvidenceCount=c.skipped_no_evidence_count,
                        successRate=round(c.success_count / denom, 4) if denom else 0.0,
                        failureRate=round(c.failure_count / denom, 4) if denom else 0.0,
                        invalidJsonRate=round(c.invalid_json_count / denom, 4) if denom else 0.0,
                        timeoutRate=round(c.timeout_count / denom, 4) if denom else 0.0,
                        rateLimitRate=round(c.rate_limit_count / denom, 4) if denom else 0.0,
                        avgLatencyMs=round(c.total_latency_ms / denom, 2) if denom else 0.0,
                        minLatencyMs=round(c.min_latency_ms, 2) if c.min_latency_ms is not None else None,
                        maxLatencyMs=round(c.max_latency_ms, 2) if c.max_latency_ms is not None else None,
                    )
                )

            a = self._agreement
            total_pairs = a.total_evaluated_pairs
            disagreed_total = a.majority_count + a.disagreement_count
            agreement_stats = AgreementMonitoringStats(
                totalEvaluatedPairs=total_pairs,
                unanimousCount=a.unanimous_count,
                majorityCount=a.majority_count,
                disagreementCount=a.disagreement_count,
                insufficientCount=a.insufficient_count,
                agreementRate=round(a.unanimous_count / total_pairs, 4) if total_pairs else 0.0,
                disagreementRate=round(disagreed_total / total_pairs, 4) if total_pairs else 0.0,
                note=AGREEMENT_SAFETY_NOTE,
            )

        return PerformanceMetricsResponse(
            models=model_stats,
            agreement=agreement_stats,
        )
