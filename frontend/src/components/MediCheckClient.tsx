"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import { checkInteractions } from "../api";
import { mockResponse } from "../mock";
import { sortInteractionsBySeverity } from "../severity";
import type { CheckResponse, Severity } from "../types";
import { Disclaimer } from "./Disclaimer";
import { Header } from "./Header";
import { InteractionCard } from "./InteractionCard";
import { MedicineInput } from "./MedicineInput";
import { NormalizedStrip } from "./NormalizedStrip";
import { ReviewBanner } from "./ReviewBanner";
import {
  EmptyStatePanel,
  ErrorStatePanel,
  LoadingStatePanel,
  NoInteractionsPanel,
} from "./StatePanels";

type ViewState = "empty" | "loading" | "error" | "results";
type ForcedState = "loading" | "error" | "empty" | "nointeractions" | null;

const SUMMARY_SEVERITIES: Severity[] = [
  "severe",
  "moderate",
  "minor",
  "none",
  "unknown",
];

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
  const [viewState, setViewState] = useState<ViewState>("empty");
  const [response, setResponse] = useState<CheckResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [isSlowLoading, setIsSlowLoading] = useState(false);

  const requestIdRef = useRef(0);

  const isLoading = forcedState === "loading" || viewState === "loading";

  useEffect(() => {
    if (!isLoading) return;

    const timer = setTimeout(() => {
      setIsSlowLoading(true);
    }, 8_000);

    return () => clearTimeout(timer);
  }, [isLoading]);

  async function runCheck(listToCheck: string[]) {
    if (listToCheck.length < 2) return;

    if (forcedState) {
      router.replace("/", { scroll: false });
    }

    const currentRequestId = ++requestIdRef.current;
    setIsSlowLoading(false);
    setViewState("loading");
    setErrorMessage("");

    try {
      const data = await checkInteractions(listToCheck);
      if (currentRequestId !== requestIdRef.current) return;
      setResponse(data);
      setViewState("results");
    } catch (err) {
      if (currentRequestId !== requestIdRef.current) return;
      const message =
        err instanceof Error
          ? err.message
          : "An unexpected error occurred while checking interactions.";
      setErrorMessage(message);
      setViewState("error");
    }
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

  const canCheck = medicines.length >= 2 && !isLoading;

  return (
    <div className="flex min-h-screen flex-col bg-[#FAFAF8]">
      <Header activePath="/" />

      <main className="mx-auto w-full max-w-[720px] flex-1 px-4 py-10 sm:px-6 sm:py-12">
        <section aria-labelledby="hero-heading">
          <h1
            id="hero-heading"
            className="font-serif text-[32px] leading-[1.12] tracking-[-0.02em] text-[#111214] sm:text-[40px]"
          >
            Check your medicines, with a second and third opinion.
          </h1>
          <p className="mt-3 text-[15px] leading-[1.6] text-[#6B7076] sm:text-[16px]">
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
              medicines={medicines}
              onChange={setMedicines}
              disabled={isLoading}
            />

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="submit"
                disabled={!canCheck}
                className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-[10px] bg-[#111214] px-5 py-2.5 text-[15px] font-medium text-[#FFFFFF] transition-colors duration-150 hover:bg-[#2A2C30] focus-visible:outline-2 focus-visible:outline-[#111214] focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-40"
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
                  <span>Check interactions</span>
                )}
              </button>

              {medicines.length < 2 && !isLoading && (
                <span className="text-[13px] text-[#6B7076]">
                  Add at least 2 medicines to check
                </span>
              )}
            </div>
          </form>
        </section>

        <section
          aria-label="Interaction results"
          aria-live="polite"
          className="mt-12"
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
              <NormalizedStrip medicines={effectiveResponse.medicines} />

              <p className="text-[14px] text-[#6B7076]">
                {buildSummaryLine(effectiveResponse)}
              </p>

              {anyNeedsReview && <ReviewBanner />}

              {sortedInteractions.length === 0 ? (
                <NoInteractionsPanel />
              ) : (
                <ul className="space-y-4">
                  {sortedInteractions.map((interaction, idx) => (
                    <InteractionCard
                      key={`${interaction.pair[0]}-${interaction.pair[1]}-${idx}`}
                      interaction={interaction}
                      index={idx}
                    />
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
      </main>

      <Disclaimer />
    </div>
  );
}
