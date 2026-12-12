import { SEVERITY_PALETTE } from "../severity";
import type { Severity } from "../types";

interface SeverityBadgeProps {
  severity: Severity;
}

export function SeverityBadge({ severity }: SeverityBadgeProps) {
  const palette = SEVERITY_PALETTE[severity];

  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider whitespace-nowrap"
      style={{
        color: palette.text,
        backgroundColor: palette.tint,
        borderColor: palette.border,
      }}
    >
      <span
        className="h-1.5 w-1.5 rounded-full shrink-0"
        style={{ backgroundColor: palette.text }}
        aria-hidden="true"
      />
      {palette.label}
    </span>
  );
}
