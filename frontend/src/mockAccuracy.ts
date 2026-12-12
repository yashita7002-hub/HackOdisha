import type { AccuracyResults } from "./types";

export const mockAccuracyResults: AccuracyResults = {
  totalCases: 120,
  models: [
    {
      name: "Model A (70B Instruct)",
      accuracy: 0.78,
      severeRecall: 0.84,
      falseAlarmRate: 0.14,
    },
    {
      name: "Model B (32B Medical)",
      accuracy: 0.75,
      severeRecall: 0.81,
      falseAlarmRate: 0.16,
    },
    {
      name: "Model C (27B General)",
      accuracy: 0.72,
      severeRecall: 0.79,
      falseAlarmRate: 0.19,
    },
  ],
  consensus: {
    accuracy: 0.86,
    severeRecall: 0.93,
    falseAlarmRate: 0.09,
  },
};
