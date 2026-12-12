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
                  ? "border-[#D0D5DD] bg-[#F2F4F7] text-[#667085]"
                  : "border-[#E8E6E1] bg-[#FFFFFF] text-[#6B7076]"
              )}
            >
              <span className="font-medium text-[#111214]">{entry.input}</span>
              <span aria-hidden="true">→</span>
              <span>{resolvedText}</span>
            </span>
          );
        })}
      </div>

      {hasUnknown && (
        <p className="text-[13.5px] text-[#667085]">
          We couldn&apos;t identify some medicines. Check the spelling or ask a pharmacist.
        </p>
      )}
    </div>
  );
}
