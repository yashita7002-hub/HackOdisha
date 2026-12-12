export type Severity = "none" | "minor" | "moderate" | "severe" | "unknown";

export type InteractionStatus =
  | "DOCUMENTED"
  | "NO_DOCUMENTED_INTERACTION"
  | "NOT_CHECKED"
  | "INSUFFICIENT_OR_CONFLICTING";

export type Confidence = "high" | "medium" | "low";

export type EvidenceCoverageStatus = "available" | "partial" | "unavailable";

export type AgreementStatus =
  | "unanimous"
  | "majority"
  | "disagreement"
  | "insufficient";

export interface MedicineEntry {
  input: string;
  generic: string | string[];
  synonyms?: string[];
  classes?: string[];
}

export interface ModelVote {
  model: string;
  severity: Severity;
  reasoning: string;
  available?: boolean;
  error?: string | null;
}

export interface EvidenceCitation {
  source: string;
  section: string;
  snippet: string;
  verified: boolean;
}

export interface EvidenceCoverage {
  status: EvidenceCoverageStatus;
  sourcesWithEvidence: string[];
  totalDrugsInPair: number;
  summary: string;
  note: string;
  sectionsSearched?: string[];
  termsSearched?: string[];
  matchedTerms?: string[];
  unmatchedTerms?: string[];
  retrievalFailedDrugs?: string[];
}

export interface EvidenceCoverageSummary {
  totalPairs: number;
  availablePairs: number;
  partialPairs: number;
  unavailablePairs: number;
  overallStatus: EvidenceCoverageStatus;
  note: string;
}

export interface Interaction {
  pair: [string, string];
  status?: InteractionStatus;
  severity: Severity;
  confidence: Confidence;
  needsReview: boolean;
  explanation: string;
  advice: string;
  evidenceQuote: string;
  modelVotes: ModelVote[];
  citations?: EvidenceCitation[];
  respondingModels?: number;
  unavailableModels?: number;
  evidenceCoverage?: EvidenceCoverage | null;
}

export interface DuplicateIngredientWarning {
  ingredient: string;
  sources: string[];
  warning: string;
  needsReview: boolean;
}

export interface PairwiseMatrixEntry {
  pair: [string, string];
  status?: InteractionStatus;
  severity: Severity;
  confidence: Confidence;
  needsReview: boolean;
  evidenceCoverage: EvidenceCoverageStatus;
  hasInteraction: boolean | null;
}

export interface PairwiseMatrix {
  medicines: string[];
  totalPairs: number;
  pairs: PairwiseMatrixEntry[];
}

export interface ExplainabilityItem {
  pair: [string, string];
  status?: InteractionStatus;
  consensusSeverity: Severity;
  confidence: Confidence;
  needsReview: boolean;
  agreementStatus: AgreementStatus;
  hasDisagreement: boolean;
  evidenceCoverage: EvidenceCoverage;
  evidenceQuote: string;
  evidenceQuoteVerified: boolean;
  supportingEvidencePreview: string;
  modelVotes: ModelVote[];
  citations?: EvidenceCitation[];
  respondingModels?: number;
  unavailableModels?: number;
  disclaimer: string;
}

export interface CheckResponse {
  medicines: MedicineEntry[];
  interactions: Interaction[];
  duplicateIngredients?: DuplicateIngredientWarning[];
  evidenceCoverageSummary?: EvidenceCoverageSummary | null;
  pairwiseMatrix?: PairwiseMatrix | null;
  explainability?: ExplainabilityItem[];
}

export interface ModelPerformanceStats {
  model: string;
  totalCalls: number;
  successCount: number;
  failureCount: number;
  timeoutCount: number;
  rateLimitCount: number;
  invalidJsonCount: number;
  skippedNoEvidenceCount: number;
  successRate: number;
  failureRate: number;
  invalidJsonRate: number;
  timeoutRate: number;
  rateLimitRate: number;
  avgLatencyMs: number;
  minLatencyMs: number | null;
  maxLatencyMs: number | null;
}

export interface AgreementMonitoringStats {
  totalEvaluatedPairs: number;
  unanimousCount: number;
  majorityCount: number;
  disagreementCount: number;
  insufficientCount: number;
  agreementRate: number;
  disagreementRate: number;
  note: string;
}

export interface PerformanceMetricsResponse {
  models: ModelPerformanceStats[];
  agreement: AgreementMonitoringStats;
}

// Mirrors backend/eval/results.json summary payload.
export interface AccuracyResults {
  totalCases: number;
  models: {
    name: string;
    accuracy: number;
    severeRecall?: number;
    falseAlarmRate?: number;
  }[];
  consensus: {
    accuracy: number;
    severeRecall?: number;
    falseAlarmRate?: number;
  };
}
