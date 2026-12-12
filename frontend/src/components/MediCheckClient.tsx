"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import clsx from "clsx";
import { Loader2 } from "lucide-react";
import { checkInteractions } from "../api";
import { mockResponse } from "../mock";
import { sortInteractionsBySeverity } from "../severity";
import type { CheckResponse, ExplainabilityItem, Severity } from "../types";
import { Disclaimer } from "./Disclaimer";
import { DuplicateIngredientsBanner } from "./DuplicateIngredientsBanner";
import { EvidenceCoverageSummaryCard } from "./EvidenceCoverageBadge";
import { ExplainabilityDashboard } from "./ExplainabilityDashboard";
import { Header } from "./Header";
import { InteractionCard } from "./InteractionCard";
import { MedicineInput } from "./MedicineInput";
import { NormalizedStrip } from "./NormalizedStrip";
import { PairwiseMatrixPanel } from "./PairwiseMatrixPanel";
import { ReviewBanner } from "./ReviewBanner";
import {
  EmptyStatePanel,
  ErrorStatePanel,
  LoadingStatePanel,
  NoInteractionsPanel,
} from "./StatePanels";

type ViewState = "empty" | "loading" | "error" | "results";
type ForcedState = "loading" | "error" | "empty" | "nointeractions" | null;
type ResultsTab = "cards" | "matrix" | "explainability";

function canonicalPairKey(pair: [string, string]): string {
  const [a, b] = [pair[0].trim().toLowerCase(), pair[1].trim().toLowerCase()].sort();
  return `${a}||${b}`;
}

const SUMMARY_SEVERITIES: Severity[] = [
  "severe",
  "moderate",
  "minor",
  "none",
  "unknown",
];

function normalizeForComparison(list: string[]): string {
  return [...list]
    .map((item) => item.trim().toLowerCase())
    .sort()
    .join("\0");
}

function haveMedicinesChanged(
  current: string[],
  checked: string[] | null
): boolean {
  if (!checked) return false;
  return normalizeForComparison(current) !== normalizeForComparison(checked);
}

function buildSummaryLine(response: CheckResponse): string {
  const medCount = response.medicines.length;
  const pairCount = response.interactions.length;

  const medLabel = `${medCount} ${medCount === 1 ? "medicine" : "medicines"}`;
  const pairLabel = `${pairCount} ${pairCount === 1 ? "pair" : "pairs"} checked`;

  const counts: Partial<Record<Severity, number>> = {};
  for (const interaction of response.interactions) {
    counts[interaction.severity] = (counts[interaction.severity] ?? 0) + 1;
  }

  const breakdown = SUMMARY_SEVERITIES.filter((sev) => (counts[sev] ?? 0) > 0)
    .map((sev) => `${counts[sev]} ${sev}`)
    .join(", ");

  return breakdown
    ? `${medLabel} · ${pairLabel} · ${breakdown}`
    : `${medLabel} · ${pairLabel}`;
}

export function MediCheckClient() {
  const searchParams = useSearchParams();
  const router = useRouter();

  const stateParam = searchParams.get("state");
  const forcedState: ForcedState =
    stateParam === "loading" ||
    stateParam === "error" ||
    stateParam === "empty" ||
    stateParam === "nointeractions"
      ? stateParam
      : null;

  const [medicines, setMedicines] = useState<string[]>([]);
  const [lastCheckedMedicines, setLastCheckedMedicines] = useState<
    string[] | null
  >(null);
  const [viewState, setViewState] = useState<ViewState>("empty");
  const [response, setResponse] = useState<CheckResponse | null>(null);
  const [checkCount, setCheckCount] = useState(0);
  const [inputResetKey, setInputResetKey] = useState(0);
  const [errorMessage, setErrorMessage] = useState("");
  const [isSlowLoading, setIsSlowLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<ResultsTab>("cards");

  const requestIdRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const shouldScrollToResultsRef = useRef(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const inputSectionRef = useRef<HTMLElement>(null);
  const resultsSectionRef = useRef<HTMLElement>(null);

  const isLoading = forcedState === "loading" || viewState === "loading";

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!isLoading) return;

    const timer = setTimeout(() => {
      setIsSlowLoading(true);
    }, 8_000);

    return () => clearTimeout(timer);
  }, [isLoading]);

  useEffect(() => {
    if (viewState === "results" && shouldScrollToResultsRef.current) {
      shouldScrollToResultsRef.current = false;
      resultsSectionRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    }
  }, [viewState, checkCount]);

  async function runCheck(listToCheck: string[]) {
    if (listToCheck.length < 2) return;

    if (forcedState) {
      router.replace("/", { scroll: false });
    }

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const currentRequestId = ++requestIdRef.current;
    const snapshot = [...listToCheck];
    shouldScrollToResultsRef.current = true;
    setIsSlowLoading(false);
    setViewState("loading");
    setErrorMessage("");

    try {
      const data = await checkInteractions(snapshot, controller.signal);
      if (
        controller.signal.aborted ||
        currentRequestId !== requestIdRef.current
      ) {
        return;
      }
      setResponse(data);
      setLastCheckedMedicines(snapshot);
      setActiveTab("cards");
      setCheckCount((prev) => prev + 1);
      setViewState("results");
    } catch (err) {
      if (
        (err instanceof DOMException && err.name === "AbortError") ||
        controller.signal.aborted ||
        currentRequestId !== requestIdRef.current
      ) {
        return;
      }
      shouldScrollToResultsRef.current = false;
      const message =
        err instanceof Error
          ? err.message
          : "An unexpected error occurred while checking interactions.";
      setErrorMessage(message);
      setViewState("error");
    }
  }

  function handleStartOver() {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    requestIdRef.current += 1;
    shouldScrollToResultsRef.current = false;

    setMedicines([]);
    setLastCheckedMedicines(null);
    setResponse(null);
    setErrorMessage("");
    setIsSlowLoading(false);
    setActiveTab("cards");
    setViewState("empty");
    setInputResetKey((prev) => prev + 1);

    if (forcedState) {
      router.replace("/", { scroll: false });
    }

    requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
  }

  function handleEditMedicines() {
    inputSectionRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });
    inputRef.current?.focus({ preventScroll: true });
  }

  function handleSelectPreset(presetMedicines: string[]) {
    setMedicines(presetMedicines);
    if (forcedState) {
      router.replace("/", { scroll: false });
    }
  }

  const effectiveState: ViewState = forcedState
    ? forcedState === "nointeractions"
      ? "results"
      : forcedState
    : viewState;

  const effectiveResponse: CheckResponse | null = useMemo(() => {
    if (forcedState === "nointeractions") {
      return {
        medicines: mockResponse.medicines.slice(0, 2),
        interactions: [],
      };
    }
    return response;
  }, [forcedState, response]);

  const sortedInteractions = useMemo(() => {
    if (!effectiveResponse) return [];
    return sortInteractionsBySeverity(effectiveResponse.interactions);
  }, [effectiveResponse]);

  const anyNeedsReview = useMemo(
    () => sortedInteractions.some((item) => item.needsReview),
    [sortedInteractions]
  );

  const duplicateWarnings = useMemo(
    () => effectiveResponse?.duplicateIngredients ?? [],
    [effectiveResponse]
  );

  const explainabilityByPair = useMemo(() => {
    const map = new Map<string, ExplainabilityItem>();
    for (const item of effectiveResponse?.explainability ?? []) {
      map.set(canonicalPairKey(item.pair), item);
    }
    return map;
  }, [effectiveResponse]);

  const sortedExplainability = useMemo(() => {
    if (!effectiveResponse?.explainability?.length) return [];
    const ordered: ExplainabilityItem[] = [];
    const seen = new Set<string>();
    for (const interaction of sortedInteractions) {
      const key = canonicalPairKey(interaction.pair);
      const match = explainabilityByPair.get(key);
      if (match && !seen.has(key)) {
        seen.add(key);
        ordered.push(match);
      }
    }
    for (const item of effectiveResponse.explainability) {
      const key = canonicalPairKey(item.pair);
      if (!seen.has(key)) {
        seen.add(key);
        ordered.push(item);
      }
    }
    return ordered;
  }, [effectiveResponse, sortedInteractions, explainabilityByPair]);

  const hasMatrix =
    Boolean(effectiveResponse?.pairwiseMatrix) &&
    (effectiveResponse?.pairwiseMatrix?.pairs.length ?? 0) > 0;
  const hasExplainability = sortedExplainability.length > 0;

  const hasResults = effectiveResponse !== null;
  const isStale =
    effectiveState === "results" &&
    hasResults &&
    !forcedState &&
    haveMedicinesChanged(medicines, lastCheckedMedicines);

  const canCheck = medicines.length >= 2 && !isLoading;
  const showStartOver = medicines.length > 0 || hasResults;

  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <Header activePath="/" />

      <main className="mx-auto w-full max-w-[720px] flex-1 px-4 py-10 sm:px-6 sm:py-12">
        <section ref={inputSectionRef} aria-labelledby="hero-heading">
          <h1
            id="hero-heading"
            className="font-serif text-[32px] leading-[1.12] tracking-[-0.02em] text-ink sm:text-[40px]"
          >
            Check your medicines, with a second and third opinion.
          </h1>
          <p className="mt-3 text-[15px] leading-[1.6] text-ink-soft sm:text-[16px]">
            Enter Indian brand names or generics to review drug-label evidence
            across three independent AI models.
          </p>

          <form
            className="mt-8 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void runCheck(medicines);
            }}
          >
            <MedicineInput
              key={inputResetKey}
              medicines={medicines}
              onChange={setMedicines}
              disabled={isLoading}
              inputRef={inputRef}
            />

            {isStale && (
              <p className="text-[13px] text-muted">
                Medicines changed. Press Check again to update results.
              </p>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="submit"
                disabled={!canCheck}
                className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-[10px] bg-accent px-5 py-2.5 text-[15px] font-medium text-on-accent transition-colors duration-150 hover:bg-accent-hover focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {isLoading ? (
                  <>
                    <Loader2
                      className="h-4 w-4 animate-spin"
                      aria-hidden="true"
                    />
                    <span>Checking interactions…</span>
                  </>
                ) : (
                  <span>{hasResults ? "Check again" : "Check interactions"}</span>
                )}
              </button>

              {showStartOver && (
                <button
                  type="button"
                  onClick={handleStartOver}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-[10px] border border-hairline-strong bg-transparent px-4 py-2.5 text-[15px] font-medium text-ink transition-colors duration-150 hover:bg-accent-tint focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
                >
                  Start over
                </button>
              )}

              {medicines.length < 2 && !isLoading && (
                <span className="text-[13px] text-muted">
                  Add at least 2 medicines to check
                </span>
              )}
            </div>
          </form>
        </section>

        <section
          ref={resultsSectionRef}
          aria-label="Interaction results"
          aria-live="polite"
          className="mt-12 scroll-mt-6"
        >
          {effectiveState === "empty" && (
            <EmptyStatePanel onSelectPreset={handleSelectPreset} />
          )}

          {effectiveState === "loading" && (
            <LoadingStatePanel isSlow={isSlowLoading} />
          )}

          {effectiveState === "error" && (
            <ErrorStatePanel
              message={
                forcedState === "error"
                  ? "Unable to reach the interaction service. Check your connection or backend server."
                  : errorMessage
              }
              onRetry={() => {
                if (medicines.length >= 2) {
                  void runCheck(medicines);
                } else {
                  setViewState("empty");
                  if (forcedState) {
                    router.replace("/", { scroll: false });
                  }
                }
              }}
            />
          )}

          {effectiveState === "results" && effectiveResponse && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[12px] font-medium uppercase tracking-wider text-muted">
                  Results
                </span>
                <button
                  type="button"
                  onClick={handleEditMedicines}
                  className="inline-flex min-h-[44px] items-center px-1 text-[14px] font-medium text-accent underline-offset-4 transition-colors duration-150 hover:underline focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
                >
                  Edit medicines
                </button>
              </div>

              {isStale && (
                <p className="border-l-2 border-moderate-border pl-3 text-[13px] text-moderate-text">
                  Results are from your previous list
                </p>
              )}

              <div
                className={clsx(
                  "space-y-6 transition-opacity duration-150",
                  isStale && "opacity-60"
                )}
              >
                <NormalizedStrip medicines={effectiveResponse.medicines} />

                <p className="text-[14px] text-muted">
                  {buildSummaryLine(effectiveResponse)}
                </p>

                {duplicateWarnings.length > 0 && (
                  <DuplicateIngredientsBanner warnings={duplicateWarnings} />
                )}

                {anyNeedsReview && <ReviewBanner />}

                {effectiveResponse.evidenceCoverageSummary && (
                  <EvidenceCoverageSummaryCard
                    summary={effectiveResponse.evidenceCoverageSummary}
                  />
                )}

                {(hasMatrix || hasExplainability) && (
                  <div
                    role="tablist"
                    aria-label="Result views"
                    className="flex flex-wrap gap-1.5 rounded-[12px] border border-hairline bg-surface-sunk p-1"
                  >
                    <button
                      type="button"
                      role="tab"
                      aria-selected={activeTab === "cards"}
                      onClick={() => setActiveTab("cards")}
                      className={clsx(
                        "min-h-[40px] flex-1 rounded-[9px] px-3 py-1.5 text-[13.5px] font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2",
                        activeTab === "cards"
                          ? "bg-surface text-ink shadow-xs"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      Interactions ({sortedInteractions.length})
                    </button>
                    {hasMatrix && (
                      <button
                        type="button"
                        role="tab"
                        aria-selected={activeTab === "matrix"}
                        onClick={() => setActiveTab("matrix")}
                        className={clsx(
                          "min-h-[40px] flex-1 rounded-[9px] px-3 py-1.5 text-[13.5px] font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2",
                          activeTab === "matrix"
                            ? "bg-surface text-ink shadow-xs"
                            : "text-muted hover:text-ink"
                        )}
                      >
                        Pairwise matrix (
                        {effectiveResponse.pairwiseMatrix?.totalPairs ?? 0})
                      </button>
                    )}
                    {hasExplainability && (
                      <button
                        type="button"
                        role="tab"
                        aria-selected={activeTab === "explainability"}
                        onClick={() => setActiveTab("explainability")}
                        className={clsx(
                          "min-h-[40px] flex-1 rounded-[9px] px-3 py-1.5 text-[13.5px] font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2",
                          activeTab === "explainability"
                            ? "bg-surface text-ink shadow-xs"
                            : "text-muted hover:text-ink"
                        )}
                      >
                        Explainability
                      </button>
                    )}
                  </div>
                )}

                {activeTab === "cards" &&
                  (sortedInteractions.length === 0 ? (
                    <NoInteractionsPanel />
                  ) : (
                    <ul key={checkCount} className="space-y-4">
                      {sortedInteractions.map((interaction, idx) => (
                        <InteractionCard
                          key={`${checkCount}-${interaction.pair[0]}-${interaction.pair[1]}-${idx}`}
                          interaction={interaction}
                          index={idx}
                          explainability={explainabilityByPair.get(
                            canonicalPairKey(interaction.pair)
                          )}
                        />
                      ))}
                    </ul>
                  ))}

                {activeTab === "matrix" && effectiveResponse.pairwiseMatrix && (
                  <PairwiseMatrixPanel
                    matrix={effectiveResponse.pairwiseMatrix}
                  />
                )}

                {activeTab === "explainability" && (
                  <ExplainabilityDashboard items={sortedExplainability} />
                )}
              </div>
            </div>
          )}
        </section>
      </main>

      <Disclaimer />
    </div>
  );
}
