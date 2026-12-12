import clsx from "clsx";
import { CheckCircle2, XCircle } from "lucide-react";
import {
  formatMedicineName,
  getBadgeStyle,
  getInteractionStatus,
} from "../severity";
import type { ExplainabilityItem, Interaction } from "../types";
import { ConfidenceBadge } from "./ConfidenceBadge";
import {
  EvidenceCoverageBadge,
  EvidenceCoverageDetail,
} from "./EvidenceCoverageBadge";
import { ModelVotesPanel } from "./ModelVotesPanel";
import { SeverityBadge } from "./SeverityBadge";

interface InteractionCardProps {
  interaction: Interaction;
  index: number;
  explainability?: ExplainabilityItem;
}

export function InteractionCard({
  interaction,
  index,
  explainability,
}: InteractionCardProps) {
  const status = getInteractionStatus(interaction);
  const palette = getBadgeStyle(interaction.severity, status);
  const isSevere = interaction.severity === "severe" && status === "DOCUMENTED";

  const pairTitle = `${formatMedicineName(
    interaction.pair[0]
  )} + ${formatMedicineName(interaction.pair[1])}`;

  const respondingVotes = interaction.modelVotes.filter(
    (vote) => vote.available !== false
  );
  const unavailableCount =
    interaction.unavailableModels ??
    interaction.modelVotes.length - respondingVotes.length;
  const agreeingVotes = respondingVotes.filter(
    (vote) => vote.severity === interaction.severity
  ).length;

  const showAgreementLine =
    respondingVotes.length > 0 && status !== "NO_DOCUMENTED_INTERACTION";

  return (
    <li
      className={clsx(
        "card-stagger rounded-[14px] border border-hairline bg-surface p-5 sm:p-6",
        isSevere && "border-t-[3px]"
      )}
      style={{
        borderTopColor: isSevere ? palette.text : undefined,
        animationDelay: `${index * 40}ms`,
      }}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h3 className="text-[18px] font-medium leading-snug text-ink">
          {pairTitle}
        </h3>
        <SeverityBadge severity={interaction.severity} status={status} />
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-2.5 text-[13px] text-muted">
        <ConfidenceBadge confidence={interaction.confidence} />
        {interaction.evidenceCoverage && (
          <EvidenceCoverageBadge status={interaction.evidenceCoverage.status} />
        )}
        {showAgreementLine && (
          <span>
            {unavailableCount > 0
              ? `${agreeingVotes} of ${respondingVotes.length} responding models agree (${unavailableCount} unavailable)`
              : `${agreeingVotes} of ${respondingVotes.length} models agree`}
          </span>
        )}
        {interaction.needsReview && (
          <span className="inline-flex items-center rounded-full border border-moderate-border bg-moderate-tint px-2.5 py-0.5 text-[12px] font-medium text-moderate-text">
            Needs pharmacist review
          </span>
        )}
      </div>

      <p className="mt-4 text-[15px] leading-[1.6] text-ink-soft">
        {interaction.explanation}
      </p>

      <div
        className="mt-4 border-l-2 pl-3.5"
        style={{ borderColor: palette.text }}
      >
        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
          Advice
        </p>
        <p className="mt-1 text-[15px] leading-[1.6] text-ink-soft">
          {interaction.advice}
        </p>
        {isSevere && (
          <p className="mt-1.5 text-[14px] font-medium text-severe-text">
            Consult a doctor or pharmacist before taking these together.
          </p>
        )}
      </div>

      {interaction.evidenceCoverage && (
        <EvidenceCoverageDetail coverage={interaction.evidenceCoverage} />
      )}

      <div className="mt-4 rounded-r-[8px] border-l-2 border-hairline bg-surface-sunk py-2.5 pl-3.5 pr-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
            {interaction.citations && interaction.citations.length > 0
              ? `Source citation (${interaction.citations[0].source} · ${interaction.citations[0].section})`
              : "From the drug label"}
          </p>
          {explainability && status === "DOCUMENTED" && (
            explainability.evidenceQuoteVerified ? (
              <span className="inline-flex items-center gap-1 text-[11.5px] font-medium text-safe-text">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Verified verbatim
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-[11.5px] font-medium text-unknown-text">
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Not verified verbatim
              </span>
            )
          )}
        </div>
        {interaction.evidenceQuote ? (
          <blockquote className="mt-1 font-serif text-[16px] italic leading-[1.55] text-ink-soft">
            &ldquo;{interaction.evidenceQuote}&rdquo;
          </blockquote>
        ) : (
          <p className="mt-1 text-[14px] text-muted">
            {status === "NO_DOCUMENTED_INTERACTION"
              ? "Both drug labels were retrieved and searched (generic names, synonyms, and drug classes); no interaction was documented. Absence of evidence is not proof of safety."
              : status === "NOT_CHECKED"
                ? "Retrieval or model verification failed for this pair, so no label citation could be verified."
                : interaction.evidenceCoverage?.status === "unavailable"
                  ? "No drug-label evidence found for this pair. Absence of evidence does not mean no interaction exists."
                  : "No verbatim drug-label quote verified for this pair."}
          </p>
        )}
      </div>

      {interaction.modelVotes.length > 0 && (
        <div className="mt-5">
          <ModelVotesPanel
            cardSeverity={interaction.severity}
            modelVotes={interaction.modelVotes}
          />
        </div>
      )}
    </li>
  );
}
