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
          "text-[13.5px] leading-[1.55] text-ink-soft",
          !expanded && "line-clamp-6"
        )}
      >
        {text}
      </p>
      {(isClamped || expanded) && (
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="mt-1 inline-flex min-h-[44px] items-center text-[12px] font-medium text-accent underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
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

  if (modelVotes.length === 0) {
    return null;
  }

  const respondingVotes = modelVotes.filter((vote) => vote.available !== false);
  const unavailableCount = modelVotes.length - respondingVotes.length;

  const allRespondingEqual =
    respondingVotes.length > 0 &&
    respondingVotes.every(
      (vote) => vote.severity === respondingVotes[0].severity
    );

  return (
    <div className="border-t border-hairline pt-3">
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={panelId}
        onClick={() => setIsOpen((prev) => !prev)}
        className="inline-flex min-h-[44px] items-center gap-2 rounded-[8px] px-1 text-[14px] font-medium text-ink transition-colors duration-150 hover:text-accent focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
      >
        <span>Compare model votes</span>
        <ChevronDown
          className={clsx(
            "h-4 w-4 text-muted transition-transform duration-200 ease-out",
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
                "mb-3 rounded-[8px] border px-3 py-1.5 text-[12.5px] font-medium",
                respondingVotes.length === 0
                  ? "border-moderate-border bg-moderate-tint text-moderate-text"
                  : allRespondingEqual
                    ? "border-safe-border bg-safe-tint text-safe-text"
                    : "border-moderate-border bg-moderate-tint text-moderate-text"
              )}
            >
              {respondingVotes.length === 0
                ? "All models were unavailable for this pair"
                : allRespondingEqual
                  ? unavailableCount > 0
                    ? `All ${respondingVotes.length} responding models agree (${unavailableCount} unavailable)`
                    : "All models agree"
                  : "Responding models disagree on this pair"}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {modelVotes.map((vote, index) => {
                const shortName = vote.model.split("/").pop() || vote.model;
                const isUnavailable = vote.available === false;
                const differsFromCard =
                  !isUnavailable && vote.severity !== cardSeverity;

                return (
                  <div
                    key={`${vote.model}-${index}`}
                    className={clsx(
                      "flex flex-col gap-2.5 rounded-[10px] border bg-surface-sunk p-3",
                      isUnavailable
                        ? "border-dashed border-unknown-border opacity-80"
                        : differsFromCard
                          ? "border-dashed border-moderate-border"
                          : "border-hairline"
                    )}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span
                        title={vote.model}
                        className="truncate font-mono text-[12px] text-muted"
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

                    <ReasoningText
                      text={
                        isUnavailable
                          ? vote.error || vote.reasoning || "Model unavailable."
                          : vote.reasoning
                      }
                    />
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
