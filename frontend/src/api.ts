import { mockResponse } from "./mock";
import type {
  CheckResponse,
  Confidence,
  Interaction,
  MedicineEntry,
  ModelVote,
  Severity,
} from "./types";

const VALID_SEVERITIES = new Set<Severity>([
  "none",
  "minor",
  "moderate",
  "severe",
  "unknown",
]);

const VALID_CONFIDENCES = new Set<Confidence>(["high", "medium", "low"]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isMedicineEntry(value: unknown): value is MedicineEntry {
  if (!isRecord(value)) return false;
  if (typeof value.input !== "string") return false;
  if (typeof value.generic === "string") return true;
  return (
    Array.isArray(value.generic) &&
    value.generic.every((item) => typeof item === "string")
  );
}

function isModelVote(value: unknown): value is ModelVote {
  if (!isRecord(value)) return false;
  return (
    typeof value.model === "string" &&
    typeof value.severity === "string" &&
    VALID_SEVERITIES.has(value.severity as Severity) &&
    typeof value.reasoning === "string"
  );
}

function isInteraction(value: unknown): value is Interaction {
  if (!isRecord(value)) return false;
  if (
    !Array.isArray(value.pair) ||
    value.pair.length !== 2 ||
    typeof value.pair[0] !== "string" ||
    typeof value.pair[1] !== "string"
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

function isCheckResponse(value: unknown): value is CheckResponse {
  if (!isRecord(value)) return false;
  return (
    Array.isArray(value.medicines) &&
    value.medicines.every(isMedicineEntry) &&
    Array.isArray(value.interactions) &&
    value.interactions.every(isInteraction)
  );
}

const REQUEST_TIMEOUT_MS = 60_000;
const MOCK_DELAY_MS = 1_500;

export async function checkInteractions(
  medicines: string[],
  externalSignal?: AbortSignal
): Promise<CheckResponse> {
  const useMock = process.env.NEXT_PUBLIC_USE_MOCK !== "false";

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

  const baseUrl = (
    process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
  ).replace(/\/+$/, "");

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
        if (isRecord(errBody) && typeof errBody.detail === "string") {
          detail = errBody.detail;
        }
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
