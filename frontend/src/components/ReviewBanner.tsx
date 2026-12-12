import { ShieldAlert } from "lucide-react";

export function ReviewBanner() {
  return (
    <div
      role="status"
      className="flex items-start gap-3 rounded-[14px] border border-[#FEDF89] bg-[#FFFAEB] p-4 text-[#B54708]"
    >
      <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <div className="text-[14px] leading-[1.55]">
        <p className="font-semibold">Needs pharmacist review</p>
        <p className="mt-0.5 text-[#93370D]">
          The models disagreed or the evidence was thin for one or more pairs
          below. Please confirm these with a pharmacist before making any
          decisions.
        </p>
      </div>
    </div>
  );
}
