import type { Interaction, Severity } from "./types";

export const SEVERITY_RANK: Record<Severity, number> = {
  severe: 3,
  moderate: 2,
  minor: 1,
  none: 0,
  unknown: -1,
};

export interface SeverityStyle {
  label: string;
  text: string;
  tint: string;
  border: string;
}

export const SEVERITY_PALETTE: Record<Severity, SeverityStyle> = {
  severe: {
    label: "SEVERE",
    text: "#B42318",
    tint: "#FEF3F2",
    border: "#FECDCA",
  },
  moderate: {
    label: "MODERATE",
    text: "#B54708",
    tint: "#FFFAEB",
    border: "#FEDF89",
  },
  minor: {
    label: "MINOR",
    text: "#067647",
    tint: "#ECFDF3",
    border: "#ABEFC6",
  },
  none: {
    label: "NONE",
    text: "#067647",
    tint: "#ECFDF3",
    border: "#ABEFC6",
  },
  unknown: {
    label: "UNKNOWN",
    text: "#575C63",
    tint: "#F1EFEA",
    border: "#D6D1C7",
  },
};

export function sortInteractionsBySeverity(
  interactions: Interaction[]
): Interaction[] {
  return [...interactions].sort(
    (a, b) => SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity]
  );
}

export function formatMedicineName(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return "";
  return trimmed
    .split(/\s+/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
