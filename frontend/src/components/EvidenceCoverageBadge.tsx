import { FileCheck2, FileQuestion, FileWarning } from "lucide-react";
import type {
  EvidenceCoverage,
  EvidenceCoverageStatus,
  EvidenceCoverageSummary,
} from "../types";

const COVERAGE_META: Record<
  EvidenceCoverageStatus,
  {
    label: string;
    shortLabel: string;
    text: string;
    tint: string;
    border: string;
  }
> = {
  available: {
    label: "Evidence: Available",
    shortLabel: "Available",
    text: "var(--safe-text)",
    tint: "var(--safe-tint)",
    border: "var(--safe-border)",
  },
  partial: {
    label: "Evidence: Partial",
    shortLabel: "Partial",
    text: "var(--moderate-text)",
    tint: "var(--moderate-tint)",
    border: "var(--moderate-border)",
  },
  unavailable: {
    label: "Evidence: Unavailable",
    shortLabel: "Unavailable",
    text: "var(--unknown-text)",
    tint: "var(--unknown-tint)",
    border: "var(--unknown-border)",
  },
};

export function EvidenceCoverageBadge({
  status,
  compact = false,
}: {
  status: EvidenceCoverageStatus;
  compact?: boolean;
}) {
  const meta = COVERAGE_META[status];
  const Icon =
    status === "available"
      ? FileCheck2
      : status === "partial"
        ? FileWarning
        : FileQuestion;

  return (
    <span
      className="inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11.5px] font-medium whitespace-nowrap"
      style={{
        color: meta.text,
        backgroundColor: meta.tint,
        borderColor: meta.border,
      }}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{compact ? meta.shortLabel : meta.label}</span>
    </span>
  );
}

export function EvidenceCoverageDetail({
  coverage,
}: {
  coverage: EvidenceCoverage;
}) {
  return (
    <div className="mt-3 rounded-[10px] border border-hairline bg-surface-sunk px-3.5 py-2.5 text-[13px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">
          Evidence coverage
        </span>
        <EvidenceCoverageBadge status={coverage.status} />
      </div>
      <p className="mt-1.5 leading-[1.5] text-ink-soft">{coverage.summary}</p>
      <p className="mt-1 text-[12px] leading-[1.45] text-muted">
        {coverage.note}
      </p>
    </div>
  );
}

export function EvidenceCoverageSummaryCard({
  summary,
}: {
  summary: EvidenceCoverageSummary;
}) {
  if (summary.totalPairs === 0) return null;

  return (
    <section
      aria-label="Evidence coverage summary"
      className="rounded-[14px] border border-hairline bg-surface p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[12px] font-semibold uppercase tracking-wider text-muted">
          Drug-label evidence coverage
        </h2>
        <EvidenceCoverageBadge status={summary.overallStatus} />
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2.5">
        <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
          <p className="text-[11.5px] text-muted">Available</p>
          <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-safe-text">
            {summary.availablePairs}
          </p>
        </div>
        <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
          <p className="text-[11.5px] text-muted">Partial</p>
          <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-moderate-text">
            {summary.partialPairs}
          </p>
        </div>
        <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
          <p className="text-[11.5px] text-muted">Unavailable</p>
          <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-unknown-text">
            {summary.unavailablePairs}
          </p>
        </div>
      </div>

      <p className="mt-3 text-[12.5px] leading-[1.5] text-muted">
        {summary.note} Missing label evidence does not mean a pair is safe or
        interaction-free.
      </p>
    </section>
  );
}
