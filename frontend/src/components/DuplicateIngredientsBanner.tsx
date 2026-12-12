import { AlertTriangle } from "lucide-react";
import { formatMedicineName } from "../severity";
import type { DuplicateIngredientWarning } from "../types";

interface DuplicateIngredientsBannerProps {
  warnings: DuplicateIngredientWarning[];
}

export function DuplicateIngredientsBanner({
  warnings,
}: DuplicateIngredientsBannerProps) {
  if (warnings.length === 0) return null;

  return (
    <section
      role="alert"
      aria-label="Duplicate active ingredient warnings"
      className="rounded-[14px] border border-severe-border bg-severe-tint p-4 sm:p-5"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle
          className="mt-0.5 h-5 w-5 shrink-0 text-severe-text"
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1 space-y-3">
          <div>
            <p className="text-[12px] font-semibold uppercase tracking-wider text-severe-text">
              Duplicate active ingredient detected
            </p>
            <p className="mt-0.5 text-[14px] leading-[1.55] text-ink-soft">
              {warnings.length === 1
                ? "Two or more of your submitted medicines contain the same active ingredient."
                : `${warnings.length} active ingredients appear across multiple submitted medicines.`}
            </p>
          </div>

          <ul className="space-y-2.5">
            {warnings.map((item) => (
              <li
                key={item.ingredient}
                className="rounded-[10px] border border-severe-border bg-surface p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[15px] font-semibold text-ink">
                    {formatMedicineName(item.ingredient)}
                  </span>
                  {item.needsReview && (
                    <span className="inline-flex items-center rounded-full border border-moderate-border bg-moderate-tint px-2.5 py-0.5 text-[11.5px] font-medium text-moderate-text">
                      Confirm with doctor or pharmacist
                    </span>
                  )}
                </div>

                <div
                  className="mt-2 flex flex-wrap items-center gap-1.5"
                  aria-label={`Medicines containing ${item.ingredient}`}
                >
                  <span className="text-[12.5px] text-muted">Found in:</span>
                  {item.sources.map((source, idx) => (
                    <span
                      key={`${item.ingredient}-${source}-${idx}`}
                      className="inline-flex items-center rounded-full border border-hairline bg-surface-sunk px-2.5 py-0.5 text-[12.5px] font-medium text-ink"
                    >
                      {source}
                    </span>
                  ))}
                </div>

                <p className="mt-2 text-[13.5px] leading-[1.55] text-ink-soft">
                  {item.warning}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
