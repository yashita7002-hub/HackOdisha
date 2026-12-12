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
    text: "var(--severe-text)",
    tint: "var(--severe-tint)",
    border: "var(--severe-border)",
  },
  moderate: {
    label: "MODERATE",
    text: "var(--moderate-text)",
    tint: "var(--moderate-tint)",
    border: "var(--moderate-border)",
  },
  minor: {
    label: "MINOR",
    text: "var(--safe-text)",
    tint: "var(--safe-tint)",
    border: "var(--safe-border)",
  },
  none: {
    label: "NONE",
    text: "var(--safe-text)",
    tint: "var(--safe-tint)",
    border: "var(--safe-border)",
  },
  unknown: {
    label: "UNKNOWN",
    text: "var(--unknown-text)",
    tint: "var(--unknown-tint)",
    border: "var(--unknown-border)",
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
