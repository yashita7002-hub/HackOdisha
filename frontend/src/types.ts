export type Severity = "none" | "minor" | "moderate" | "severe" | "unknown";

export type Confidence = "high" | "medium" | "low";

export interface MedicineEntry {
  input: string;
  generic: string | string[];
}

export interface ModelVote {
  model: string;
  severity: Severity;
  reasoning: string;
}

export interface Interaction {
  pair: [string, string];
  severity: Severity;
  confidence: Confidence;
  needsReview: boolean;
  explanation: string;
  advice: string;
  evidenceQuote: string;
  modelVotes: ModelVote[];
}

export interface CheckResponse {
  medicines: MedicineEntry[];
  interactions: Interaction[];
}

// Confirm the shape with Member 4 (eval).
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
