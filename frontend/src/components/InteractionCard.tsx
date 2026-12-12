import clsx from "clsx";
import { SEVERITY_PALETTE, formatMedicineName } from "../severity";
import type { Interaction } from "../types";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { ModelVotesPanel } from "./ModelVotesPanel";
import { SeverityBadge } from "./SeverityBadge";

interface InteractionCardProps {
  interaction: Interaction;
  index: number;
}

export function InteractionCard({ interaction, index }: InteractionCardProps) {
  const palette = SEVERITY_PALETTE[interaction.severity];
  const isSevere = interaction.severity === "severe";

  const pairTitle = `${formatMedicineName(
    interaction.pair[0]
  )} + ${formatMedicineName(interaction.pair[1])}`;

  const agreeingVotes = interaction.modelVotes.filter(
    (vote) => vote.severity === interaction.severity
  ).length;

  return (
    <li
      className={clsx(
        "card-stagger rounded-[14px] border border-[#E8E6E1] bg-[#FFFFFF] p-5 sm:p-6",
        isSevere && "border-t-[3px]"
      )}
      style={{
        borderTopColor: isSevere ? palette.text : undefined,
        animationDelay: `${index * 40}ms`,
      }}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h3 className="text-[18px] font-medium leading-snug text-[#111214]">
          {pairTitle}
        </h3>
        <SeverityBadge severity={interaction.severity} />
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-2.5 text-[13px] text-[#6B7076]">
        <ConfidenceBadge confidence={interaction.confidence} />
        <span>
          {agreeingVotes} of {interaction.modelVotes.length} models agree
        </span>
        {interaction.needsReview && (
          <span className="inline-flex items-center rounded-full border border-[#FEDF89] bg-[#FFFAEB] px-2.5 py-0.5 text-[12px] font-medium text-[#B54708]">
            Needs pharmacist review
          </span>
        )}
      </div>

      <p className="mt-4 text-[15px] leading-[1.6] text-[#111214]">
        {interaction.explanation}
      </p>

      <div
        className="mt-4 border-l-2 pl-3.5"
        style={{ borderColor: palette.text }}
      >
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#6B7076]">
          Advice
        </p>
        <p className="mt-1 text-[15px] leading-[1.6] text-[#111214]">
          {interaction.advice}
        </p>
        {isSevere && (
          <p className="mt-1.5 text-[14px] font-medium text-[#B42318]">
            Consult a doctor or pharmacist before taking these together.
          </p>
        )}
      </div>

      <div className="mt-4 border-l-2 border-[#E8E6E1] pl-3.5">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#6B7076]">
          From the drug label
        </p>
        {interaction.evidenceQuote ? (
          <blockquote className="mt-1 font-serif text-[16px] italic leading-[1.55] text-[#6B7076]">
            &ldquo;{interaction.evidenceQuote}&rdquo;
          </blockquote>
        ) : (
          <p className="mt-1 text-[14px] text-[#6B7076]">
            No label evidence found for this pair.
          </p>
        )}
      </div>

      <div className="mt-5">
        <ModelVotesPanel
          cardSeverity={interaction.severity}
          modelVotes={interaction.modelVotes}
        />
      </div>
    </li>
  );
}
