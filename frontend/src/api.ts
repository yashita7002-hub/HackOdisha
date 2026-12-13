import { mockResponse } from "./mock";
import type {
  AgreementMonitoringStats,
  AgreementStatus,
  CheckResponse,
  Confidence,
  DuplicateIngredientWarning,
  EvidenceCoverage,
  EvidenceCoverageStatus,
  EvidenceCoverageSummary,
  ExplainabilityItem,
  Interaction,
  InteractionStatus,
  MedicineEntry,
  ModelPerformanceStats,
  ModelVote,
  PairwiseMatrix,
  PairwiseMatrixEntry,
  PerformanceMetricsResponse,
  Severity,
} from "./types";

const VALID_SEVERITIES = new Set<Severity>([
  "none",
  "minor",
  "moderate",
  "severe",
  "unknown",
]);

const VALID_INTERACTION_STATUSES = new Set<InteractionStatus>([
  "DOCUMENTED",
  "NO_DOCUMENTED_INTERACTION",
  "NOT_CHECKED",
  "INSUFFICIENT_OR_CONFLICTING",
]);

const VALID_CONFIDENCES = new Set<Confidence>(["high", "medium", "low"]);

const VALID_COVERAGE_STATUSES = new Set<EvidenceCoverageStatus>([
  "available",
  "partial",
  "unavailable",
]);

const VALID_AGREEMENT_STATUSES = new Set<AgreementStatus>([
  "unanimous",
  "majority",
  "disagreement",
  "insufficient",
]);

export function getApiBaseUrl(): string {
  return (
    process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
  ).replace(/\/+$/, "");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isNullableFiniteNumber(value: unknown): value is number | null {
  return value === null || isFiniteNumber(value);
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function isPairTuple(value: unknown): value is [string, string] {
  return (
    Array.isArray(value) &&
    value.length === 2 &&
    typeof value[0] === "string" &&
    typeof value[1] === "string"
  );
}

function isMedicineEntry(value: unknown): value is MedicineEntry {
  if (!isRecord(value)) return false;
  if (typeof value.input !== "string") return false;
  if (typeof value.generic === "string") return true;
  return isStringArray(value.generic);
}

function isModelVote(value: unknown): value is ModelVote {
  if (!isRecord(value)) return false;
  if (value.available !== undefined && typeof value.available !== "boolean") {
    return false;
  }
  if (
    value.error !== undefined &&
    value.error !== null &&
    typeof value.error !== "string"
  ) {
    return false;
  }
  return (
    typeof value.model === "string" &&
    typeof value.severity === "string" &&
    VALID_SEVERITIES.has(value.severity as Severity) &&
    typeof value.reasoning === "string"
  );
}

function isEvidenceCitation(value: unknown): boolean {
  if (!isRecord(value)) return false;
  return (
    typeof value.source === "string" &&
    typeof value.section === "string" &&
    typeof value.snippet === "string" &&
    typeof value.verified === "boolean"
  );
}

function isEvidenceCoverage(value: unknown): value is EvidenceCoverage {
  if (!isRecord(value)) return false;
  if (
    value.sectionsSearched !== undefined &&
    !isStringArray(value.sectionsSearched)
  ) {
    return false;
  }
  if (value.termsSearched !== undefined && !isStringArray(value.termsSearched)) {
    return false;
  }
  if (value.matchedTerms !== undefined && !isStringArray(value.matchedTerms)) {
    return false;
  }
  if (
    value.unmatchedTerms !== undefined &&
    !isStringArray(value.unmatchedTerms)
  ) {
    return false;
  }
  if (
    value.retrievalFailedDrugs !== undefined &&
    !isStringArray(value.retrievalFailedDrugs)
  ) {
    return false;
  }
  return (
    typeof value.status === "string" &&
    VALID_COVERAGE_STATUSES.has(value.status as EvidenceCoverageStatus) &&
    isStringArray(value.sourcesWithEvidence) &&
    isFiniteNumber(value.totalDrugsInPair) &&
    typeof value.summary === "string" &&
    typeof value.note === "string"
  );
}

function isEvidenceCoverageSummary(
  value: unknown
): value is EvidenceCoverageSummary {
  if (!isRecord(value)) return false;
  return (
    isFiniteNumber(value.totalPairs) &&
    isFiniteNumber(value.availablePairs) &&
    isFiniteNumber(value.partialPairs) &&
    isFiniteNumber(value.unavailablePairs) &&
    typeof value.overallStatus === "string" &&
    VALID_COVERAGE_STATUSES.has(value.overallStatus as EvidenceCoverageStatus) &&
    typeof value.note === "string"
  );
}

function isInteraction(value: unknown): value is Interaction {
  if (!isRecord(value)) return false;
  if (!isPairTuple(value.pair)) return false;
  if (
    value.status !== undefined &&
    (typeof value.status !== "string" ||
      !VALID_INTERACTION_STATUSES.has(value.status as InteractionStatus))
  ) {
    return false;
  }
  if (
    value.citations !== undefined &&
    (!Array.isArray(value.citations) || !value.citations.every(isEvidenceCitation))
  ) {
    return false;
  }
  if (
    value.evidenceCoverage !== undefined &&
    value.evidenceCoverage !== null &&
    !isEvidenceCoverage(value.evidenceCoverage)
  ) {
    return false;
  }
  return (
    typeof value.severity === "string" &&
    VALID_SEVERITIES.has(value.severity as Severity) &&
    typeof value.confidence === "string" &&
    VALID_CONFIDENCES.has(value.confidence as Confidence) &&
    typeof value.needsReview === "boolean" &&
    typeof value.explanation === "string" &&
    typeof value.advice === "string" &&
    typeof value.evidenceQuote === "string" &&
    Array.isArray(value.modelVotes) &&
    value.modelVotes.every(isModelVote)
  );
}

function isDuplicateIngredientWarning(
  value: unknown
): value is DuplicateIngredientWarning {
  if (!isRecord(value)) return false;
  return (
    typeof value.ingredient === "string" &&
    isStringArray(value.sources) &&
    typeof value.warning === "string" &&
    typeof value.needsReview === "boolean"
  );
}

function isPairwiseMatrixEntry(value: unknown): value is PairwiseMatrixEntry {
  if (!isRecord(value)) return false;
  if (
    value.status !== undefined &&
    (typeof value.status !== "string" ||
      !VALID_INTERACTION_STATUSES.has(value.status as InteractionStatus))
  ) {
    return false;
  }
  return (
    isPairTuple(value.pair) &&
    typeof value.severity === "string" &&
    VALID_SEVERITIES.has(value.severity as Severity) &&
    typeof value.confidence === "string" &&
    VALID_CONFIDENCES.has(value.confidence as Confidence) &&
    typeof value.needsReview === "boolean" &&
    typeof value.evidenceCoverage === "string" &&
    VALID_COVERAGE_STATUSES.has(
      value.evidenceCoverage as EvidenceCoverageStatus
    ) &&
    (value.hasInteraction === null || typeof value.hasInteraction === "boolean")
  );
}

function isPairwiseMatrix(value: unknown): value is PairwiseMatrix {
  if (!isRecord(value)) return false;
  return (
    isStringArray(value.medicines) &&
    isFiniteNumber(value.totalPairs) &&
    Array.isArray(value.pairs) &&
    value.pairs.every(isPairwiseMatrixEntry)
  );
}

function isExplainabilityItem(value: unknown): value is ExplainabilityItem {
  if (!isRecord(value)) return false;
  if (
    value.status !== undefined &&
    (typeof value.status !== "string" ||
      !VALID_INTERACTION_STATUSES.has(value.status as InteractionStatus))
  ) {
    return false;
  }
  return (
    isPairTuple(value.pair) &&
    typeof value.consensusSeverity === "string" &&
    VALID_SEVERITIES.has(value.consensusSeverity as Severity) &&
    typeof value.confidence === "string" &&
    VALID_CONFIDENCES.has(value.confidence as Confidence) &&
    typeof value.needsReview === "boolean" &&
    typeof value.agreementStatus === "string" &&
    VALID_AGREEMENT_STATUSES.has(value.agreementStatus as AgreementStatus) &&
    typeof value.hasDisagreement === "boolean" &&
    isEvidenceCoverage(value.evidenceCoverage) &&
    typeof value.evidenceQuote === "string" &&
    typeof value.evidenceQuoteVerified === "boolean" &&
    typeof value.supportingEvidencePreview === "string" &&
    Array.isArray(value.modelVotes) &&
    value.modelVotes.every(isModelVote) &&
    typeof value.disclaimer === "string"
  );
}

export function isCheckResponse(value: unknown): value is CheckResponse {
  if (!isRecord(value)) return false;
  if (
    !Array.isArray(value.medicines) ||
    !value.medicines.every(isMedicineEntry) ||
    !Array.isArray(value.interactions) ||
    !value.interactions.every(isInteraction)
  ) {
    return false;
  }
  if (
    value.duplicateIngredients !== undefined &&
    (!Array.isArray(value.duplicateIngredients) ||
      !value.duplicateIngredients.every(isDuplicateIngredientWarning))
  ) {
    return false;
  }
  if (
    value.evidenceCoverageSummary !== undefined &&
    value.evidenceCoverageSummary !== null &&
    !isEvidenceCoverageSummary(value.evidenceCoverageSummary)
  ) {
    return false;
  }
  if (
    value.pairwiseMatrix !== undefined &&
    value.pairwiseMatrix !== null &&
    !isPairwiseMatrix(value.pairwiseMatrix)
  ) {
    return false;
  }
  if (
    value.explainability !== undefined &&
    (!Array.isArray(value.explainability) ||
      !value.explainability.every(isExplainabilityItem))
  ) {
    return false;
  }
  return true;
}

function isModelPerformanceStats(
  value: unknown
): value is ModelPerformanceStats {
  if (!isRecord(value)) return false;
  return (
    typeof value.model === "string" &&
    isFiniteNumber(value.totalCalls) &&
    isFiniteNumber(value.successCount) &&
    isFiniteNumber(value.failureCount) &&
    isFiniteNumber(value.timeoutCount) &&
    isFiniteNumber(value.rateLimitCount) &&
    isFiniteNumber(value.invalidJsonCount) &&
    isFiniteNumber(value.skippedNoEvidenceCount) &&
    isFiniteNumber(value.successRate) &&
    isFiniteNumber(value.failureRate) &&
    isFiniteNumber(value.invalidJsonRate) &&
    isFiniteNumber(value.timeoutRate) &&
    isFiniteNumber(value.rateLimitRate) &&
    isFiniteNumber(value.avgLatencyMs) &&
    isNullableFiniteNumber(value.minLatencyMs) &&
    isNullableFiniteNumber(value.maxLatencyMs)
  );
}

function isAgreementMonitoringStats(
  value: unknown
): value is AgreementMonitoringStats {
  if (!isRecord(value)) return false;
  return (
    isFiniteNumber(value.totalEvaluatedPairs) &&
    isFiniteNumber(value.unanimousCount) &&
    isFiniteNumber(value.majorityCount) &&
    isFiniteNumber(value.disagreementCount) &&
    isFiniteNumber(value.insufficientCount) &&
    isFiniteNumber(value.agreementRate) &&
    isFiniteNumber(value.disagreementRate) &&
    typeof value.note === "string"
  );
}

export function isPerformanceMetricsResponse(
  value: unknown
): value is PerformanceMetricsResponse {
  if (!isRecord(value)) return false;
  return (
    Array.isArray(value.models) &&
    value.models.every(isModelPerformanceStats) &&
    isAgreementMonitoringStats(value.agreement)
  );
}

function extractErrorDetail(errBody: unknown): string {
  if (!isRecord(errBody)) return "";
  if (typeof errBody.detail === "string") {
    return errBody.detail;
  }
  if (Array.isArray(errBody.detail)) {
    const messages = errBody.detail
      .map((item) => {
        if (isRecord(item) && typeof item.msg === "string") {
          return item.msg;
        }
        return "";
      })
      .filter(Boolean);
    return messages.join("; ");
  }
  return "";
}

const REQUEST_TIMEOUT_MS = 60_000;
const METRICS_TIMEOUT_MS = 15_000;
const MOCK_DELAY_MS = 1_500;

export async function checkInteractions(
  medicines: string[],
  externalSignal?: AbortSignal
): Promise<CheckResponse> {
  // Default to the real FastAPI backend; mock data requires explicit opt-in.
  const useMock = process.env.NEXT_PUBLIC_USE_MOCK === "true";

  if (useMock) {
    await new Promise<void>((resolve, reject) => {
      if (externalSignal?.aborted) {
        reject(new DOMException("The operation was aborted.", "AbortError"));
        return;
      }

      const onAbort = () => {
        clearTimeout(timerId);
        reject(new DOMException("The operation was aborted.", "AbortError"));
      };

      const timerId = setTimeout(() => {
        externalSignal?.removeEventListener("abort", onAbort);
        resolve();
      }, MOCK_DELAY_MS);

      externalSignal?.addEventListener("abort", onAbort, { once: true });
    });
    return mockResponse;
  }

  const baseUrl = getApiBaseUrl();
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    controller.abort();
  };

  if (externalSignal) {
    if (externalSignal.aborted) {
      throw new DOMException("The operation was aborted.", "AbortError");
    }
    externalSignal.addEventListener("abort", onExternalAbort, { once: true });
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, REQUEST_TIMEOUT_MS);

  try {
    let response: Response;
    try {
      response = await fetch(`${baseUrl}/api/check`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ medicines, language: "en" }),
        signal: controller.signal,
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        if (externalSignal?.aborted && !timedOut) {
          throw error;
        }
        throw new Error(
          "The request timed out after 60 seconds. Please try again."
        );
      }
      throw new Error(
        "Unable to reach the interaction service. Check your connection or backend server."
      );
    }

    if (!response.ok) {
      let detail = "";
      try {
        const errBody: unknown = await response.json();
        detail = extractErrorDetail(errBody);
      } catch {
        // Ignore JSON parse errors on error bodies
      }
      throw new Error(
        detail
          ? `Server error (${response.status}): ${detail}`
          : `Server responded with status ${response.status}.`
      );
    }

    let data: unknown;
    try {
      data = await response.json();
    } catch {
      throw new Error("Received an unreadable JSON response from the server.");
    }

    if (!isCheckResponse(data)) {
      throw new Error(
        "Received an unexpected response format from the server."
      );
    }

    return data;
  } finally {
    clearTimeout(timeoutId);
    externalSignal?.removeEventListener("abort", onExternalAbort);
  }
}

export async function fetchPerformanceMetrics(
  externalSignal?: AbortSignal
): Promise<PerformanceMetricsResponse> {
  const baseUrl = getApiBaseUrl();
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    controller.abort();
  };

  if (externalSignal) {
    if (externalSignal.aborted) {
      throw new DOMException("The operation was aborted.", "AbortError");
    }
    externalSignal.addEventListener("abort", onExternalAbort, { once: true });
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, METRICS_TIMEOUT_MS);

  try {
    let response: Response;
    try {
      response = await fetch(`${baseUrl}/api/metrics`, {
        method: "GET",
        cache: "no-store",
        signal: controller.signal,
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        if (externalSignal?.aborted && !timedOut) {
          throw error;
        }
        throw new Error(
          "Metrics request timed out. Please check if the backend is running."
        );
      }
      throw new Error(
        "Unable to load model performance metrics. Check that the backend server is reachable."
      );
    }

    if (!response.ok) {
      let detail = "";
      try {
        const errBody: unknown = await response.json();
        detail = extractErrorDetail(errBody);
      } catch {
        // Ignore non-JSON error body
      }
      throw new Error(
        detail
          ? `Metrics server error (${response.status}): ${detail}`
          : `Metrics endpoint returned status ${response.status}.`
      );
    }

    let data: unknown;
    try {
      data = await response.json();
    } catch {
      throw new Error("Received unreadable JSON from the metrics endpoint.");
    }

    if (!isPerformanceMetricsResponse(data)) {
      throw new Error(
        "Received an unexpected payload format from the metrics endpoint."
      );
    }

    return data;
  } finally {
    clearTimeout(timeoutId);
    externalSignal?.removeEventListener("abort", onExternalAbort);
  }
}
