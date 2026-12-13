"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight, Database, ShieldCheck } from "lucide-react";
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
    <div className="space-y-10 sm:space-y-12">
      <section
        aria-labelledby="accuracy-heading"
        className="grid items-center gap-8 lg:grid-cols-[minmax(0,1fr)_320px] lg:gap-14"
      >
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-accent-border bg-accent-tint px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-accent">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Evaluation benchmark
          </span>
          <h1
            id="accuracy-heading"
            className="mt-5 max-w-[650px] font-serif text-[42px] leading-[1.04] tracking-[-0.035em] text-ink sm:text-[54px]"
          >
            Consensus vs best single model
          </h1>
          <p className="mt-5 max-w-[620px] text-[16px] leading-[1.75] text-ink-soft sm:text-[17px]">
            See how agreement across three open-weight models compares with
            each model on known drug-interaction pairs.
          </p>
        </div>

        <div className="relative overflow-hidden rounded-[26px] bg-gradient-to-br from-[#174d43] via-[#176b5b] to-[#25816a] p-6 text-white shadow-xl shadow-[#174d43]/15 sm:p-7">
          <div
            aria-hidden="true"
            className="absolute -right-10 -top-14 h-44 w-44 rounded-full border border-white/10"
          />
          <div className="relative flex items-center justify-between">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-white/75">
              Consensus accuracy
            </p>
            <ShieldCheck className="h-5 w-5 text-[#b8e4ce]" aria-hidden="true" />
          </div>
          <p className="relative mt-5 font-serif text-[68px] leading-none tracking-tight">
            {consensusPct}
            <span className="ml-1 text-[30px] text-white/75">%</span>
          </p>
          <div className="relative mt-5 flex items-center justify-between gap-3 border-t border-white/20 pt-4">
            <div>
              <p className="text-[13px] text-white/75">
                {deltaPts >= 0 ? "+" : ""}
                {deltaPts} percentage points vs best single model
              </p>
              <p className="mt-1 text-[12px] text-white/60">
                Best single model: {bestSinglePct}%
              </p>
            </div>
            <ArrowUpRight
              className="h-5 w-5 shrink-0 text-[#b8e4ce]"
              aria-hidden="true"
            />
          </div>
          {!isLoading && isFallback && (
            <p className="relative mt-4 text-[11px] text-white/60">
              Showing sample benchmark data
            </p>
          )}
        </div>
      </section>

      <section
        aria-label="Benchmark summary"
        className="grid gap-3 sm:grid-cols-3"
      >
        <div className="rounded-[18px] border border-hairline bg-white/80 p-5 shadow-sm">
          <div className="flex items-center gap-2 text-muted">
            <Database className="h-4 w-4" aria-hidden="true" />
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em]">
              Interaction pairs
            </p>
          </div>
          <p className="mt-3 font-serif text-[34px] leading-none text-ink">
            {results.totalCases}
          </p>
          <p className="mt-1.5 text-[13px] text-ink-soft">
            Cases in this evaluation
          </p>
        </div>
        <div className="rounded-[18px] border border-hairline bg-white/80 p-5 shadow-sm">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
            Best individual accuracy
          </p>
          <p className="mt-3 font-serif text-[34px] leading-none text-ink">
            {bestSinglePct}%
          </p>
          <p className="mt-1.5 text-[13px] text-ink-soft">
            Highest score from one model
          </p>
        </div>
        <div className="rounded-[18px] border border-hairline bg-white/80 p-5 shadow-sm">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
            Consensus severe recall
          </p>
          <p className="mt-3 font-serif text-[34px] leading-none text-ink">
            {formatMetric(results.consensus.severeRecall)}
          </p>
          <p className="mt-1.5 text-[13px] text-ink-soft">
            Severe interactions identified
          </p>
        </div>
      </section>

      <section aria-labelledby="chart-heading" className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-accent">
            Side by side
          </p>
          <h2
            id="chart-heading"
            className="mt-1 font-serif text-[28px] tracking-tight text-ink sm:text-[32px]"
          >
            Accuracy by approach
          </h2>
        </div>

        <div className="rounded-[20px] border border-hairline bg-white/85 p-5 shadow-sm sm:p-7">
          <div className="space-y-6">
            {comparisonRows.map((row) => {
              const pct = toPercent(row.accuracy);
              return (
                <div key={row.name} className="space-y-2.5">
                  <div className="flex items-center justify-between gap-4">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <span
                        className={
                          row.isConsensus
                            ? "truncate text-[14px] font-semibold text-ink"
                            : "truncate text-[14px] text-ink-soft"
                        }
                      >
                        {row.name}
                      </span>
                      {row.isConsensus && (
                        <span className="hidden rounded-full bg-accent-tint px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-accent sm:inline-flex">
                          Consensus
                        </span>
                      )}
                    </div>
                    <span
                      className={
                        row.isConsensus
                          ? "shrink-0 text-[15px] font-semibold tabular-nums text-accent"
                          : "shrink-0 text-[14px] tabular-nums text-ink-soft"
                      }
                    >
                      {pct}%
                    </span>
                  </div>
                  <div
                    className="h-3 w-full overflow-hidden rounded-full bg-surface-sunk"
                    role="img"
                    aria-label={`${row.name}: ${pct}% accuracy`}
                  >
                    <div
                      className={
                        row.isConsensus
                          ? "h-full rounded-full bg-gradient-to-r from-[#176b5b] to-[#62aa83] transition-[width] duration-200 ease-out"
                          : "h-full rounded-full bg-hairline-strong transition-[width] duration-200 ease-out"
                      }
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="mt-6 flex justify-between border-t border-hairline pt-3 text-[11px] tabular-nums text-muted">
            <span>0%</span>
            <span>25%</span>
            <span>50%</span>
            <span>75%</span>
            <span>100%</span>
          </div>
        </div>
      </section>

      <section aria-labelledby="table-heading" className="space-y-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-accent">
            All metrics
          </p>
          <h2
            id="table-heading"
            className="mt-1 font-serif text-[28px] tracking-tight text-ink sm:text-[32px]"
          >
            Detailed breakdown
          </h2>
        </div>

        <div className="overflow-x-auto rounded-[20px] border border-hairline bg-white/85 shadow-sm">
          <table className="w-full min-w-[600px] border-collapse text-left text-[14px]">
            <thead>
              <tr className="border-b border-hairline bg-surface-sunk/70 text-[11px] uppercase tracking-[0.1em] text-muted">
                <th className="px-4 py-4 font-semibold sm:px-5">Method</th>
                <th className="px-4 py-4 text-right font-semibold sm:px-5">
                  Accuracy
                </th>
                <th className="px-4 py-4 text-right font-semibold sm:px-5">
                  Severe recall
                </th>
                <th className="px-4 py-4 text-right font-semibold sm:px-5">
                  False-alarm rate
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {comparisonRows.map((row) => (
                <tr
                  key={row.name}
                  className={
                    row.isConsensus
                      ? "bg-accent-tint/70 font-medium"
                      : "transition-colors hover:bg-surface-sunk/60"
                  }
                >
                  <td className="px-4 py-4 text-ink sm:px-5">
                    <span className="flex items-center gap-2">
                      {row.isConsensus && (
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full bg-accent"
                        />
                      )}
                      {row.name}
                    </span>
                  </td>
                  <td className="px-4 py-4 text-right tabular-nums text-ink sm:px-5">
                    {formatMetric(row.accuracy)}
                  </td>
                  <td className="px-4 py-4 text-right tabular-nums text-ink-soft sm:px-5">
                    {formatMetric(row.severeRecall)}
                  </td>
                  <td className="px-4 py-4 text-right tabular-nums text-ink-soft sm:px-5">
                    {formatMetric(row.falseAlarmRate)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="rounded-[16px] border border-hairline bg-white/65 px-4 py-3 text-[13px] leading-[1.65] text-muted">
          Evaluated on {results.totalCases} known interactions. Consensus is
          not the same as truth; models can agree and still be wrong.
        </p>
      </section>

      <PerformanceMonitoringPanel />
    </div>
  );
}
