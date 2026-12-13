"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import clsx from "clsx";
import { ChevronDown, Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { checkInteractions } from "../api";
import { mockResponse } from "../mock";
import { getInteractionStatus, sortInteractionsBySeverity } from "../severity";
import type {
  CheckResponse,
  ExplainabilityItem,
  Interaction,
  Severity,
} from "../types";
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

  const sevCounts: Partial<Record<Severity, number>> = {};
  let needsReviewUnknownCount = 0;
  let notCheckedCount = 0;
  let noDocCount = 0;

  for (const interaction of response.interactions) {
    const status = getInteractionStatus(interaction);
    if (status === "NOT_CHECKED") {
      notCheckedCount += 1;
    } else if (status === "NO_DOCUMENTED_INTERACTION") {
      noDocCount += 1;
    } else if (status === "INSUFFICIENT_OR_CONFLICTING") {
      needsReviewUnknownCount += 1;
    } else {
      sevCounts[interaction.severity] =
        (sevCounts[interaction.severity] ?? 0) + 1;
    }
  }

  const parts: string[] = [];
  for (const sev of ["severe", "moderate", "minor"] as Severity[]) {
    const c = sevCounts[sev] ?? 0;
    if (c > 0) parts.push(`${c} ${sev}`);
  }
  if (needsReviewUnknownCount > 0) {
    parts.push(`${needsReviewUnknownCount} needs review`);
  }
  if (notCheckedCount > 0) {
    parts.push(`${notCheckedCount} not checked`);
  }
  if (noDocCount > 0) {
    parts.push(`${noDocCount} no documented interaction in sources checked`);
  }

  return parts.length > 0
    ? `${medLabel} · ${pairLabel} · ${parts.join(" · ")}`
    : `${medLabel} · ${pairLabel}`;
}

function CollapsibleInteractionGroup({
  title,
  subtitle,
  interactions,
  checkCount,
  explainabilityByPair,
  tone = "neutral",
}: {
  title: string;
  subtitle: string;
  interactions: Interaction[];
  checkCount: number;
  explainabilityByPair: Map<string, ExplainabilityItem>;
  tone?: "neutral" | "warning";
}) {
  const [isOpen, setIsOpen] = useState(false);

  if (interactions.length === 0) return null;

  return (
    <div
      className={clsx(
        "rounded-[14px] border bg-surface",
        tone === "warning" ? "border-moderate-border" : "border-hairline"
      )}
    >
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((prev) => !prev)}
        className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left transition-colors duration-150 hover:bg-surface-sunk/60 focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
      >
        <div>
          <p className="text-[15px] font-medium text-ink">
            {title} ({interactions.length})
          </p>
          <p className="mt-0.5 text-[13px] text-muted">{subtitle}</p>
        </div>
        <ChevronDown
          className={clsx(
            "h-4 w-4 shrink-0 text-muted transition-transform duration-200",
            isOpen && "rotate-180"
          )}
          aria-hidden="true"
        />
      </button>

      {isOpen && (
        <ul className="space-y-4 border-t border-hairline p-4 sm:p-5">
          {interactions.map((interaction, idx) => (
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
      )}
    </div>
  );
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

  const {
    primaryInteractions,
    notCheckedInteractions,
    noDocumentedInteractions,
  } = useMemo(() => {
    const primary: Interaction[] = [];
    const notChecked: Interaction[] = [];
    const noDoc: Interaction[] = [];
    for (const item of sortedInteractions) {
      const st = getInteractionStatus(item);
      if (st === "NOT_CHECKED") {
        notChecked.push(item);
      } else if (st === "NO_DOCUMENTED_INTERACTION") {
        noDoc.push(item);
      } else {
        primary.push(item);
      }
    }
    return {
      primaryInteractions: primary,
      notCheckedInteractions: notChecked,
      noDocumentedInteractions: noDoc,
    };
  }, [sortedInteractions]);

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

      <main className="mx-auto w-full max-w-[1040px] flex-1 px-4 pt-8 pb-24 sm:px-6 sm:py-12">
        <section ref={inputSectionRef} aria-labelledby="hero-heading">
          <div className="grid items-center gap-8 lg:grid-cols-[minmax(0,1fr)_300px] lg:gap-14">
            <div className="max-w-[660px]">
              <span className="inline-flex items-center gap-2 rounded-full border border-accent-border bg-accent-tint px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-accent">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                A clearer view of medicine safety
              </span>
              <h1
                id="hero-heading"
                className="mt-5 max-w-[650px] font-serif text-[42px] leading-[1.04] tracking-[-0.035em] text-ink sm:text-[54px] lg:text-[60px]"
              >
                Check your medicines, with a{" "}
                <span className="text-accent">second and third opinion.</span>
              </h1>
              <p className="mt-5 max-w-[570px] text-[16px] leading-[1.75] text-ink-soft sm:text-[17px]">
                Enter Indian brand names or generics to review drug-label
                evidence across three independent AI models.
              </p>
            </div>

            <aside
              aria-label="How MediCheck reviews interactions"
              className="relative hidden min-h-[224px] overflow-hidden rounded-[26px] bg-gradient-to-br from-[#174d43] via-[#176b5b] to-[#25816a] p-6 text-white shadow-xl shadow-[#174d43]/15 lg:block"
            >
              <div
                aria-hidden="true"
                className="absolute -right-10 -top-14 h-44 w-44 rounded-full border border-white/10"
              />
              <div
                aria-hidden="true"
                className="absolute -right-2 -top-6 h-28 w-28 rounded-full border border-white/10"
              />
              <div className="relative flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-white/70">
                  More than one perspective
                </span>
                <ShieldCheck className="h-5 w-5 text-[#b8e4ce]" aria-hidden="true" />
              </div>
              <div className="relative mt-8 flex items-center">
                <span className="z-10 flex h-11 w-11 items-center justify-center rounded-2xl border border-white/20 bg-white/15 font-serif text-xl">
                  A
                </span>
                <span className="-ml-2 flex h-11 w-11 items-center justify-center rounded-2xl border border-white/20 bg-[#8cc6a8] font-serif text-xl text-[#163f36]">
                  B
                </span>
                <span className="-ml-2 flex h-11 w-11 items-center justify-center rounded-2xl border border-white/20 bg-[#d7e9be] font-serif text-xl text-[#163f36]">
                  C
                </span>
                <span className="ml-3 h-px flex-1 bg-white/30" />
                <span className="ml-3 flex h-9 w-9 items-center justify-center rounded-full bg-white text-accent">
                  <ShieldCheck className="h-[18px] w-[18px]" aria-hidden="true" />
                </span>
              </div>
              <p className="relative mt-5 font-serif text-[24px] leading-tight">
                Three independent reviews.
              </p>
              <p className="relative mt-1 text-[13px] leading-relaxed text-white/75">
                Evidence and disagreements, made easier to see.
              </p>
            </aside>
          </div>

          <form
            className="mt-8 space-y-4 rounded-[22px] border border-hairline bg-surface p-4 shadow-[0_16px_50px_-34px_rgba(27,65,51,0.28)] sm:mt-10 sm:p-7"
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
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-[12px] bg-accent px-5 py-2.5 text-[15px] font-semibold text-on-accent shadow-sm shadow-accent/20 transition-all duration-150 hover:-translate-y-0.5 hover:bg-accent-hover hover:shadow-md focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:translate-y-0"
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
                  className="inline-flex min-h-[48px] items-center justify-center rounded-[12px] border border-hairline-strong bg-transparent px-4 py-2.5 text-[15px] font-medium text-ink transition-colors duration-150 hover:bg-accent-tint focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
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
                    <div key={checkCount} className="space-y-4">
                      {primaryInteractions.length > 0 && (
                        <ul className="space-y-4">
                          {primaryInteractions.map((interaction, idx) => (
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
                      )}

                      <CollapsibleInteractionGroup
                        title="Not checked"
                        subtitle="We couldn't check these pairs due to a label retrieval or model failure."
                        interactions={notCheckedInteractions}
                        checkCount={checkCount}
                        explainabilityByPair={explainabilityByPair}
                        tone="warning"
                      />

                      <CollapsibleInteractionGroup
                        title="No documented interaction in sources checked"
                        subtitle="No interaction documented in the sources checked. This is not proof of safety."
                        interactions={noDocumentedInteractions}
                        checkCount={checkCount}
                        explainabilityByPair={explainabilityByPair}
                      />
                    </div>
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
