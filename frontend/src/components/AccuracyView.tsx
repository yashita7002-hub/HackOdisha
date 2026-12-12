"use client";

import { useEffect, useState } from "react";
import { mockAccuracyResults } from "../mockAccuracy";
import type { AccuracyResults } from "../types";
import { PerformanceMonitoringPanel } from "./PerformanceMonitoringPanel";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isOptionalNumber(value: unknown): value is number | undefined {
  return value === undefined || (typeof value === "number" && Number.isFinite(value));
}

function isAccuracyResults(value: unknown): value is AccuracyResults {
  if (!isRecord(value)) return false;
  if (typeof value.totalCases !== "number" || !Number.isFinite(value.totalCases)) {
    return false;
  }
  if (!Array.isArray(value.models) || value.models.length === 0) {
    return false;
  }
  const modelsValid = value.models.every(
    (model) =>
      isRecord(model) &&
      typeof model.name === "string" &&
      typeof model.accuracy === "number" &&
      Number.isFinite(model.accuracy) &&
      isOptionalNumber(model.severeRecall) &&
      isOptionalNumber(model.falseAlarmRate)
  );
  if (!modelsValid) return false;

  if (!isRecord(value.consensus)) return false;
  return (
    typeof value.consensus.accuracy === "number" &&
    Number.isFinite(value.consensus.accuracy) &&
    isOptionalNumber(value.consensus.severeRecall) &&
    isOptionalNumber(value.consensus.falseAlarmRate)
  );
}

function toPercent(value: number): number {
  const scaled = value <= 1 ? value * 100 : value;
  return Math.max(0, Math.min(100, Math.round(scaled * 10) / 10));
}

function formatMetric(value: number | undefined): string {
  if (value === undefined) return "—";
  return `${toPercent(value)}%`;
}

export function AccuracyView() {
  const [results, setResults] = useState<AccuracyResults>(mockAccuracyResults);
  const [isFallback, setIsFallback] = useState(true);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function loadResults() {
      try {
        const res = await fetch("/results.json", { cache: "no-store" });
        if (!res.ok) {
          return;
        }
        const json: unknown = await res.json();
        if (!cancelled && isAccuracyResults(json)) {
          setResults(json);
          setIsFallback(false);
        }
      } catch {
        // Fall back to mockAccuracyResults when /results.json is absent or malformed
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    void loadResults();

    return () => {
      cancelled = true;
    };
  }, []);

  const consensusPct = toPercent(results.consensus.accuracy);
  const bestSinglePct = Math.max(
    ...results.models.map((m) => toPercent(m.accuracy))
  );
  const deltaPts = Math.round((consensusPct - bestSinglePct) * 10) / 10;

  const comparisonRows = [
    {
      name: "3-Model Consensus",
      accuracy: results.consensus.accuracy,
      severeRecall: results.consensus.severeRecall,
      falseAlarmRate: results.consensus.falseAlarmRate,
      isConsensus: true,
    },
    ...results.models.map((m) => ({
      ...m,
      isConsensus: false,
    })),
  ];

  return (
    <div className="space-y-12">
      <section aria-labelledby="accuracy-heading">
        <p className="text-[12px] font-medium uppercase tracking-wider text-muted">
          Evaluation benchmark
        </p>
        <h1
          id="accuracy-heading"
          className="mt-2 font-serif text-[32px] leading-[1.12] tracking-[-0.02em] text-ink sm:text-[40px]"
        >
          Consensus vs best single model
        </h1>
        <p className="mt-3 text-[15px] leading-[1.6] text-ink-soft sm:text-[16px]">
          Comparing agreement across three open-weight models against each
          individual model on known drug-interaction pairs.
        </p>

        <div className="mt-8 rounded-[14px] border border-hairline bg-surface p-6 sm:p-8">
          <div className="flex flex-wrap items-baseline justify-between gap-4">
            <div>
              <p className="text-[12px] font-medium uppercase tracking-wider text-muted">
                Consensus accuracy
              </p>
              <p className="mt-1 font-serif text-[52px] leading-none tracking-tight text-accent sm:text-[64px]">
                {consensusPct}%
              </p>
            </div>
            <div className="text-left sm:text-right">
              <p className="text-[14px] font-medium text-ink">
                {deltaPts >= 0
                  ? `+${deltaPts} percentage points vs best single model (${bestSinglePct}%)`
                  : `${deltaPts} percentage points vs best single model (${bestSinglePct}%)`}
              </p>
              {!isLoading && isFallback && (
                <p className="mt-1 text-[12.5px] text-muted">
                  Showing sample data (no /results.json found)
                </p>
              )}
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="chart-heading" className="space-y-4">
        <h2
          id="chart-heading"
          className="text-[12px] font-medium uppercase tracking-wider text-muted"
        >
          Accuracy comparison
        </h2>

        <div className="rounded-[14px] border border-hairline bg-surface p-5 sm:p-6">
          <div className="space-y-4">
            {comparisonRows.map((row) => {
              const pct = toPercent(row.accuracy);
              return (
                <div key={row.name} className="space-y-1.5">
                  <div className="flex items-center justify-between gap-4 text-[14px]">
                    <span
                      className={
                        row.isConsensus
                          ? "font-semibold text-ink"
                          : "text-ink-soft"
                      }
                    >
                      {row.name}
                    </span>
                    <span
                      className={
                        row.isConsensus
                          ? "font-semibold tabular-nums text-ink"
                          : "tabular-nums text-ink-soft"
                      }
                    >
                      {pct}%
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-sunk">
                    <div
                      className="h-full rounded-full transition-[width] duration-200 ease-out"
                      style={{
                        width: `${pct}%`,
                        backgroundColor: row.isConsensus
                          ? "var(--accent)"
                          : "var(--hairline-strong)",
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section aria-labelledby="table-heading" className="space-y-4">
        <h2
          id="table-heading"
          className="text-[12px] font-medium uppercase tracking-wider text-muted"
        >
          Detailed breakdown
        </h2>

        <div className="overflow-x-auto rounded-[14px] border border-hairline bg-surface">
          <table className="w-full border-collapse text-left text-[14px]">
            <thead>
              <tr className="border-b border-hairline text-[12px] uppercase tracking-wider text-muted">
                <th className="px-4 py-3 font-medium sm:px-5">Method</th>
                <th className="px-4 py-3 font-medium text-right sm:px-5">
                  Accuracy
                </th>
                <th className="px-4 py-3 font-medium text-right sm:px-5">
                  Severe recall
                </th>
                <th className="px-4 py-3 font-medium text-right sm:px-5">
                  False-alarm rate
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {comparisonRows.map((row) => (
                <tr
                  key={row.name}
                  className={row.isConsensus ? "bg-surface-sunk" : undefined}
                >
                  <td
                    className={
                      row.isConsensus
                        ? "px-4 py-3.5 font-semibold text-ink sm:px-5"
                        : "px-4 py-3.5 text-ink sm:px-5"
                    }
                  >
                    {row.name}
                  </td>
                  <td className="px-4 py-3.5 text-right tabular-nums text-ink sm:px-5">
                    {formatMetric(row.accuracy)}
                  </td>
                  <td className="px-4 py-3.5 text-right tabular-nums text-ink-soft sm:px-5">
                    {formatMetric(row.severeRecall)}
                  </td>
                  <td className="px-4 py-3.5 text-right tabular-nums text-ink-soft sm:px-5">
                    {formatMetric(row.falseAlarmRate)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="text-[13.5px] leading-[1.6] text-muted">
          Evaluated on {results.totalCases} known interactions. Consensus is not
          the same as truth; models can agree and still be wrong.
        </p>
      </section>

      <PerformanceMonitoringPanel />
    </div>
  );
}
