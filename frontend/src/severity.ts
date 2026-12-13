import type { Interaction, InteractionStatus, Severity } from "./types";

export const SEVERITY_RANK: Record<Severity, number> = {
  severe: 3,
  moderate: 2,
  minor: 1,
  none: 0,
  unknown: -1,
};

export const STATUS_RANK: Record<InteractionStatus, number> = {
  DOCUMENTED: 3,
  INSUFFICIENT_OR_CONFLICTING: 2,
  NOT_CHECKED: 1,
  NO_DOCUMENTED_INTERACTION: 0,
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
    label: "NO DOCUMENTED INTERACTION",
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

export function getInteractionStatus(interaction: Interaction): InteractionStatus {
  if (interaction.status) return interaction.status;
  if (interaction.severity === "none") return "NO_DOCUMENTED_INTERACTION";
  if (interaction.severity === "unknown") return "INSUFFICIENT_OR_CONFLICTING";
  return "DOCUMENTED";
}

export function getBadgeStyle(
  severity: Severity,
  status?: InteractionStatus
): SeverityStyle {
  if (status === "NOT_CHECKED") {
    return {
      label: "NOT CHECKED",
      text: "var(--moderate-text)",
      tint: "var(--moderate-tint)",
      border: "var(--moderate-border)",
    };
  }
  if (status === "NO_DOCUMENTED_INTERACTION") {
    return {
      label: "NO DOCUMENTED INTERACTION",
      text: "var(--safe-text)",
      tint: "var(--safe-tint)",
      border: "var(--safe-border)",
    };
  }
  if (status === "INSUFFICIENT_OR_CONFLICTING") {
    return SEVERITY_PALETTE.unknown;
  }
  return SEVERITY_PALETTE[severity];
}

export function sortInteractionsBySeverity(
  interactions: Interaction[]
): Interaction[] {
  return [...interactions].sort((a, b) => {
    const sevDiff = SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity];
    if (sevDiff !== 0) return sevDiff;
    return (
      STATUS_RANK[getInteractionStatus(b)] - STATUS_RANK[getInteractionStatus(a)]
    );
  });
}

export function formatMedicineName(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return "";
  return trimmed
    .split(/\s+/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
