import clsx from "clsx";
import type { Confidence } from "../types";

interface ConfidenceBadgeProps {
  confidence: Confidence;
}

const CONFIDENCE_LABELS: Record<Confidence, string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
};

export function ConfidenceBadge({ confidence }: ConfidenceBadgeProps) {
  const isLow = confidence === "low";

  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[12px] font-medium whitespace-nowrap",
        isLow
          ? "border-moderate-border bg-moderate-tint text-moderate-text"
          : "border-hairline-strong bg-surface text-ink-soft"
      )}
    >
      {CONFIDENCE_LABELS[confidence]}
    </span>
  );
}
