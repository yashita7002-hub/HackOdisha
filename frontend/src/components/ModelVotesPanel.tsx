"use client";

import { useEffect, useId, useRef, useState } from "react";
import clsx from "clsx";
import { ChevronDown } from "lucide-react";
import type { ModelVote, Severity } from "../types";
import { SeverityBadge } from "./SeverityBadge";

interface ModelVotesPanelProps {
  cardSeverity: Severity;
  modelVotes: ModelVote[];
}

function ReasoningText({ text }: { text: string }) {
  const [expanded, setExpanded] = useState(false);
  const [isClamped, setIsClamped] = useState(false);
  const textRef = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const el = textRef.current;
    if (!el) return;

    const checkOverflow = () => {
      if (!expanded) {
        setIsClamped(el.scrollHeight > el.clientHeight + 1);
      }
    };

    checkOverflow();
    window.addEventListener("resize", checkOverflow);
    return () => window.removeEventListener("resize", checkOverflow);
  }, [text, expanded]);

  return (
    <div>
      <p
        ref={textRef}
        className={clsx(
          "text-[13.5px] leading-[1.55] text-[#575C63]",
          !expanded && "line-clamp-6"
        )}
      >
        {text}
      </p>
      {(isClamped || expanded) && (
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="mt-1 inline-flex min-h-[44px] items-center text-[12px] font-medium text-[#181A1F] underline underline-offset-2 hover:text-[#575C63] focus-visible:outline-2 focus-visible:outline-[#181A1F] focus-visible:outline-offset-2"
        >
          {expanded ? "Show less" : "Show more"}
        </button>
      )}
    </div>
  );
}

export function ModelVotesPanel({
  cardSeverity,
  modelVotes,
}: ModelVotesPanelProps) {
  const [isOpen, setIsOpen] = useState(false);
  const panelId = useId();

  const allEqual =
    modelVotes.length > 0 &&
    modelVotes.every((vote) => vote.severity === modelVotes[0].severity);

  return (
    <div className="border-t border-[#E3DFD7] pt-3">
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={panelId}
        onClick={() => setIsOpen((prev) => !prev)}
        className="inline-flex min-h-[44px] items-center gap-2 rounded-[8px] px-1 text-[14px] font-medium text-[#181A1F] transition-colors duration-150 hover:text-[#575C63] focus-visible:outline-2 focus-visible:outline-[#181A1F] focus-visible:outline-offset-2"
      >
        <span>Compare model votes</span>
        <ChevronDown
          className={clsx(
            "h-4 w-4 text-[#575C63] transition-transform duration-200 ease-out",
            isOpen && "rotate-180"
          )}
          aria-hidden="true"
        />
      </button>

      <div
        id={panelId}
        className={clsx(
          "grid transition-[grid-template-rows,opacity] duration-200 ease-out",
          isOpen ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        )}
      >
        <div className="overflow-hidden">
          <div className="pt-3">
            <div
              className={clsx(
                "mb-3 border-t-2 pt-2 text-[12.5px] font-medium",
                allEqual
                  ? "border-[#ABEFC6] text-[#067647]"
                  : "border-[#FEDF89] text-[#B54708]"
              )}
            >
              {allEqual
                ? "All models agree"
                : "Models disagree on this pair"}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {modelVotes.map((vote, index) => {
                const shortName = vote.model.split("/").pop() || vote.model;
                const differsFromCard = vote.severity !== cardSeverity;

                return (
                  <div
                    key={`${vote.model}-${index}`}
                    className={clsx(
                      "flex flex-col gap-2.5 rounded-[10px] border bg-[#F7F5F0] p-3",
                      differsFromCard
                        ? "border-dashed border-[#FEDF89]"
                        : "border-[#E3DFD7]"
                    )}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span
                        title={vote.model}
                        className="truncate font-mono text-[12px] text-[#575C63]"
                      >
                        {shortName}
                      </span>
                      <SeverityBadge severity={vote.severity} />
                    </div>

                    <ReasoningText text={vote.reasoning} />
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
