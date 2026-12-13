"use client";

import { useState } from "react";
import clsx from "clsx";
import {
  CheckCircle2,
  ChevronDown,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { formatMedicineName } from "../severity";
import type { AgreementStatus, ExplainabilityItem } from "../types";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { EvidenceCoverageBadge } from "./EvidenceCoverageBadge";
import { SeverityBadge } from "./SeverityBadge";

interface ExplainabilityDashboardProps {
  items: ExplainabilityItem[];
}

const AGREEMENT_META: Record<
  AgreementStatus,
  { label: string; className: string }
> = {
  unanimous: {
    label: "Unanimous agreement",
    className: "border-safe-border bg-safe-tint text-safe-text",
  },
  majority: {
    label: "Majority agreement (disagreement flagged)",
    className: "border-moderate-border bg-moderate-tint text-moderate-text",
  },
  disagreement: {
    label: "Three-way model disagreement",
    className: "border-severe-border bg-severe-tint text-severe-text",
  },
  insufficient: {
    label: "Insufficient signal / evidence",
    className: "border-unknown-border bg-unknown-tint text-unknown-text",
  },
};

function EvidencePreviewToggle({ preview }: { preview: string }) {
  const [open, setOpen] = useState(false);

  if (!preview) {
    return (
      <p className="text-[13px] text-muted">
        No supporting FDA drug-label excerpt was retrieved for this pair.
      </p>
    );
  }

  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex min-h-[36px] items-center gap-1.5 text-[13px] font-medium text-accent underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
      >
        <span>
          {open
            ? "Hide retrieved FDA label excerpt"
            : "View retrieved FDA label excerpt"}
        </span>
        <ChevronDown
          className={clsx(
            "h-4 w-4 transition-transform duration-150",
            open && "rotate-180"
          )}
          aria-hidden="true"
        />
      </button>
      {open && (
        <pre className="mt-2 max-h-56 overflow-y-auto whitespace-pre-wrap rounded-[10px] border border-hairline bg-surface-sunk p-3 font-mono text-[12px] leading-[1.55] text-ink-soft">
          {preview}
        </pre>
      )}
    </div>
  );
}

export function ExplainabilityDashboard({
  items,
}: ExplainabilityDashboardProps) {
  if (items.length === 0) {
    return (
      <div className="rounded-[14px] border border-hairline bg-surface p-5 text-[14px] text-muted">
        No explainability records available for this check.
      </div>
    );
  }

  return (
    <section aria-labelledby="explainability-heading" className="space-y-4">
      <div>
        <h2
          id="explainability-heading"
          className="text-[15px] font-semibold text-ink"
        >
          Explainability &amp; verification breakdown
        </h2>
        <p className="mt-0.5 text-[13px] leading-[1.5] text-muted">
          Inspect how each model voted, whether disagreements triggered safety
          escalation, and whether cited quotes were verified verbatim against
          FDA drug labels. Model agreement is not proof of medical correctness.
        </p>
      </div>

      <ul className="space-y-4">
        {items.map((item, idx) => {
          const agreeMeta = AGREEMENT_META[item.agreementStatus];
          const pairTitle = `${formatMedicineName(item.pair[0])} + ${formatMedicineName(item.pair[1])}`;

          return (
            <li
              key={`exp-${item.pair[0]}-${item.pair[1]}-${idx}`}
              className="rounded-[14px] border border-hairline bg-surface p-5 space-y-4"
            >
              {/* Header row */}
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-[17px] font-medium text-ink">
                    {pairTitle}
                  </h3>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <ConfidenceBadge confidence={item.confidence} />
                    <EvidenceCoverageBadge
                      status={item.evidenceCoverage.status}
                    />
                    <span
                      className={clsx(
                        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11.5px] font-medium",
                        agreeMeta.className
                      )}
                    >
                      {agreeMeta.label}
                    </span>
                    {item.needsReview && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-moderate-border bg-moderate-tint px-2.5 py-0.5 text-[11.5px] font-medium text-moderate-text">
                        <ShieldAlert
                          className="h-3.5 w-3.5"
                          aria-hidden="true"
                        />
                        Pharmacist review required
                      </span>
                    )}
                  </div>
                </div>
                <div className="text-right">
                  <p className="mb-1 text-[10.5px] font-semibold uppercase tracking-wider text-muted">
                    Consensus
                  </p>
                  <SeverityBadge
                    severity={item.consensusSeverity}
                    status={item.status}
                  />
                </div>
              </div>

              {/* Disagreement notice */}
              {item.hasDisagreement && (
                <div className="rounded-[10px] border border-moderate-border bg-moderate-tint px-3.5 py-2.5 text-[13px] text-moderate-text">
                  Models disagreed on this pair. MediCheck applies conservative
                  safety escalation and flags professional review rather than
                  smoothing over uncertainty.
                </div>
              )}

              {/* Individual model votes */}
              {item.modelVotes.length > 0 && (
                <div>
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-muted">
                    Individual model votes &amp; reasoning
                    {item.unavailableModels
                      ? ` (${item.unavailableModels} unavailable)`
                      : ""}
                  </p>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                    {item.modelVotes.map((vote, vIdx) => {
                      const shortName =
                        vote.model.split("/").pop() || vote.model;
                      const isUnavailable = vote.available === false;
                      const differs =
                        !isUnavailable &&
                        vote.severity !== item.consensusSeverity;
                      return (
                        <div
                          key={`${vote.model}-${vIdx}`}
                          className={clsx(
                            "rounded-[10px] border bg-surface-sunk p-3 space-y-2",
                            isUnavailable
                              ? "border-dashed border-unknown-border opacity-80"
                              : differs
                                ? "border-dashed border-moderate-border"
                                : "border-hairline"
                          )}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <span
                              title={vote.model}
                              className="truncate font-mono text-[11.5px] text-muted"
                            >
                              {shortName}
                            </span>
                            {isUnavailable ? (
                              <span className="inline-flex items-center rounded-full border border-unknown-border bg-unknown-tint px-2 py-0.5 text-[10.5px] font-semibold uppercase tracking-wider text-unknown-text">
                                UNAVAILABLE
                              </span>
                            ) : (
                              <SeverityBadge severity={vote.severity} />
                            )}
                          </div>
                          <p className="text-[13px] leading-[1.5] text-ink-soft">
                            {isUnavailable
                              ? vote.error || vote.reasoning || "Model unavailable."
                              : vote.reasoning}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Quote verification & supporting FDA evidence */}
              <div className="rounded-[10px] border border-hairline bg-surface-sunk/60 p-3.5 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                    Evidence quote verification
                  </span>
                  {item.evidenceQuoteVerified ? (
                    <span className="inline-flex items-center gap-1 text-[12px] font-medium text-safe-text">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Verified verbatim in FDA label
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[12px] font-medium text-unknown-text">
                      <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                      Not verified verbatim
                    </span>
                  )}
                </div>

                {item.evidenceQuote ? (
                  <blockquote className="border-l-2 border-hairline-strong pl-3 font-serif text-[15.5px] italic leading-[1.5] text-ink-soft">
                    &ldquo;{item.evidenceQuote}&rdquo;
                  </blockquote>
                ) : (
                  <p className="text-[13px] text-muted">
                    No verbatim quote verified for this pair (unverified or
                    paraphrased quotes are intentionally withheld).
                  </p>
                )}

                <p className="text-[12.5px] text-ink-soft">
                  {item.evidenceCoverage.summary}
                </p>

                <EvidencePreviewToggle
                  preview={item.supportingEvidencePreview}
                />
              </div>

              <p className="text-[12px] leading-[1.5] text-muted">
                {item.disclaimer}
              </p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
