import clsx from "clsx";
import type { MedicineEntry } from "../types";

interface NormalizedStripProps {
  medicines: MedicineEntry[];
}

function isUnknownGeneric(generic: string | string[]): boolean {
  if (typeof generic === "string") {
    return generic.trim().toLowerCase() === "unknown";
  }
  return generic.length === 0;
}

export function NormalizedStrip({ medicines }: NormalizedStripProps) {
  if (medicines.length === 0) return null;

  const hasUnknown = medicines.some((entry) => isUnknownGeneric(entry.generic));

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-2" aria-label="Normalized medicines">
        {medicines.map((entry, idx) => {
          const unknown = isUnknownGeneric(entry.generic);
          const resolvedText = unknown
            ? "not recognised"
            : Array.isArray(entry.generic)
              ? entry.generic.join(" + ")
              : entry.generic;

          return (
            <span
              key={`${entry.input}-${idx}`}
              className={clsx(
                "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[13px]",
                unknown
                  ? "border-unknown-border bg-unknown-tint text-unknown-text"
                  : "border-hairline bg-surface-sunk text-ink-soft"
              )}
            >
              <span className="font-medium text-ink">{entry.input}</span>
              <span aria-hidden="true">→</span>
              <span>{resolvedText}</span>
            </span>
          );
        })}
      </div>

      {hasUnknown && (
        <p className="text-[13.5px] text-muted">
          We couldn&apos;t identify some medicines. Check the spelling or ask a pharmacist.
        </p>
      )}
    </div>
  );
}
