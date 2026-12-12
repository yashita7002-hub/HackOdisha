"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw, ShieldAlert } from "lucide-react";
import { fetchPerformanceMetrics } from "../api";
import type { PerformanceMetricsResponse } from "../types";

function formatPct(rate: number): string {
  return `${Math.round(rate * 1000) / 10}%`;
}

function formatMs(ms: number | null): string {
  if (ms === null) return "—";
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)}s`;
  return `${Math.round(ms)}ms`;
}

export function PerformanceMonitoringPanel() {
  const [metrics, setMetrics] = useState<PerformanceMetricsResponse | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function fetchInitial() {
      try {
        const data = await fetchPerformanceMetrics(controller.signal);
        if (!controller.signal.aborted) {
          setMetrics(data);
          setError("");
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load operational metrics."
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void fetchInitial();
    return () => controller.abort();
  }, []);

  const handleRefresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchPerformanceMetrics();
      setMetrics(data);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load operational metrics."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const totalCallsAllModels =
    metrics?.models.reduce((sum, m) => sum + m.totalCalls, 0) ?? 0;

  return (
    <section
      aria-labelledby="monitoring-heading"
      className="space-y-4 border-t border-hairline pt-10"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="inline-flex items-center gap-1.5 text-[12px] font-medium uppercase tracking-wider text-muted">
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Technical performance metrics (not clinical accuracy)</span>
          </p>
          <h2
            id="monitoring-heading"
            className="mt-1.5 font-serif text-[26px] leading-tight text-ink sm:text-[30px]"
          >
            Live model latency &amp; reliability
          </h2>
          <p className="mt-1.5 text-[14px] leading-[1.55] text-ink-soft">
            Aggregate operational telemetry from <code className="font-mono text-[12.5px]">GET /api/metrics</code>{" "}
            since server startup. No medicine names, prompts, or API keys are
            recorded.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleRefresh()}
          disabled={loading}
          className="inline-flex min-h-[40px] items-center gap-1.5 rounded-[10px] border border-hairline-strong bg-surface px-3.5 py-2 text-[13.5px] font-medium text-ink transition-colors duration-150 hover:bg-accent-tint focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2 disabled:opacity-50"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          <span>{loading ? "Refreshing…" : "Refresh metrics"}</span>
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-[14px] border border-hairline bg-surface p-4 text-[13.5px] text-ink-soft"
        >
          <ShieldAlert
            className="mt-0.5 h-4 w-4 shrink-0 text-moderate-text"
            aria-hidden="true"
          />
          <div>
            <p className="font-medium text-ink">Metrics currently unavailable</p>
            <p className="mt-0.5 text-muted">{error}</p>
          </div>
        </div>
      )}

      {!error && loading && !metrics && (
        <div className="rounded-[14px] border border-hairline bg-surface p-6 text-[14px] text-muted">
          Loading model performance telemetry…
        </div>
      )}

      {!error && metrics && (
        <div className="space-y-4">
          {totalCallsAllModels === 0 && (
            <div className="rounded-[14px] border border-hairline bg-surface-sunk p-4 text-[13.5px] text-ink-soft">
              No live model calls have been recorded since this backend instance
              started. Run a medicine check on the Checker page and press{" "}
              <strong className="font-medium text-ink">Refresh metrics</strong>{" "}
              to inspect live latency and reliability numbers.
            </div>
          )}

          {/* Per-model operational table */}
          <div className="overflow-x-auto rounded-[14px] border border-hairline bg-surface">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead>
                <tr className="border-b border-hairline bg-surface-sunk text-[11px] font-semibold uppercase tracking-wider text-muted">
                  <th className="px-4 py-3">Model</th>
                  <th className="px-3 py-3 text-right">Calls</th>
                  <th className="px-3 py-3 text-right">Avg / Min / Max</th>
                  <th className="px-3 py-3 text-right">Success</th>
                  <th className="px-3 py-3 text-right">Fail</th>
                  <th className="px-3 py-3 text-right">Timeouts</th>
                  <th className="px-3 py-3 text-right">429</th>
                  <th className="px-3 py-3 text-right">Bad JSON</th>
                  <th className="px-4 py-3 text-right">Skipped (no evid.)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {metrics.models.map((m) => {
                  const shortName = m.model.split("/").pop() || m.model;
                  return (
                    <tr key={m.model}>
                      <td
                        title={m.model}
                        className="px-4 py-3 font-mono text-[12px] font-medium text-ink whitespace-nowrap"
                      >
                        {shortName}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-ink">
                        {m.totalCalls}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-ink-soft whitespace-nowrap">
                        {m.totalCalls > 0
                          ? `${formatMs(m.avgLatencyMs)} / ${formatMs(m.minLatencyMs)} / ${formatMs(m.maxLatencyMs)}`
                          : "—"}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-safe-text">
                        {m.totalCalls > 0 ? formatPct(m.successRate) : "—"}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-ink-soft">
                        {m.totalCalls > 0 ? formatPct(m.failureRate) : "—"}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-ink-soft whitespace-nowrap">
                        {m.timeoutCount} ({formatPct(m.timeoutRate)})
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-ink-soft whitespace-nowrap">
                        {m.rateLimitCount} ({formatPct(m.rateLimitRate)})
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-ink-soft whitespace-nowrap">
                        {m.invalidJsonCount} ({formatPct(m.invalidJsonRate)})
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-muted">
                        {m.skippedNoEvidenceCount}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Inter-model agreement & disagreement summary */}
          <div className="rounded-[14px] border border-hairline bg-surface p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-[12px] font-semibold uppercase tracking-wider text-muted">
                Inter-model consistency (operational)
              </h3>
              <span className="text-[12.5px] tabular-nums text-muted">
                {metrics.agreement.totalEvaluatedPairs} evidence-backed{" "}
                {metrics.agreement.totalEvaluatedPairs === 1 ? "pair" : "pairs"}{" "}
                evaluated
              </span>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
                <p className="text-[11.5px] text-muted">Unanimous rate</p>
                <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-ink">
                  {metrics.agreement.totalEvaluatedPairs > 0
                    ? formatPct(metrics.agreement.agreementRate)
                    : "—"}
                </p>
                <p className="text-[11px] text-muted">
                  {metrics.agreement.unanimousCount} pairs
                </p>
              </div>
              <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
                <p className="text-[11.5px] text-muted">Disagreement rate</p>
                <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-moderate-text">
                  {metrics.agreement.totalEvaluatedPairs > 0
                    ? formatPct(metrics.agreement.disagreementRate)
                    : "—"}
                </p>
                <p className="text-[11px] text-muted">
                  {metrics.agreement.majorityCount} maj ·{" "}
                  {metrics.agreement.disagreementCount} split
                </p>
              </div>
              <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
                <p className="text-[11.5px] text-muted">Insufficient signal</p>
                <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-unknown-text">
                  {metrics.agreement.insufficientCount}
                </p>
                <p className="text-[11px] text-muted">&lt;2 valid votes</p>
              </div>
              <div className="rounded-[10px] border border-hairline bg-surface-sunk px-3 py-2">
                <p className="text-[11.5px] text-muted">Privacy scope</p>
                <p className="mt-0.5 text-[13px] font-medium text-safe-text">
                  Counts only
                </p>
                <p className="text-[11px] text-muted">No drug names stored</p>
              </div>
            </div>

            <p className="mt-3 text-[12.5px] leading-[1.5] text-muted">
              {metrics.agreement.note}
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
