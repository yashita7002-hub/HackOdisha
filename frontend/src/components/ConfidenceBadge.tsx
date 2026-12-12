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
          ? "border-[#FEDF89] bg-[#FFFAEB] text-[#B54708]"
          : "border-[#E3DFD7] bg-[#FFFFFF] text-[#575C63]"
      )}
    >
      {CONFIDENCE_LABELS[confidence]}
    </span>
  );
}
