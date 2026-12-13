import { CheckCircle2, FileSearch, ShieldAlert } from "lucide-react";

const PRESETS: { label: string; medicines: string[] }[] = [
  {
    label: "Warfarin + Aspirin",
    medicines: ["Warfarin", "Aspirin"],
  },
  {
    label: "Dolo + Combiflam + Ecosprin + Warf",
    medicines: ["Dolo", "Combiflam", "Ecosprin", "Warf"],
  },
  {
    label: "Crocin + Brufen + Thyronorm",
    medicines: ["Crocin", "Brufen", "Thyronorm"],
  },
];

export function EmptyStatePanel({
  onSelectPreset,
}: {
  onSelectPreset: (medicines: string[]) => void;
}) {
  return (
    <div className="rounded-[20px] border border-hairline bg-white/75 p-5 shadow-sm sm:p-6">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[14px] bg-accent-tint text-accent">
          <FileSearch className="h-5 w-5" strokeWidth={1.7} aria-hidden="true" />
        </div>
        <div>
          <h2 className="text-[16px] font-semibold text-ink">
            Not sure where to start?
          </h2>
          <p className="mt-1 text-[14px] leading-relaxed text-ink-soft">
            Add at least two medicines, or try a sample combination.
          </p>
        </div>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2">
        {PRESETS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            onClick={() => onSelectPreset(preset.medicines)}
            className="inline-flex min-h-[42px] items-center rounded-full border border-hairline bg-surface px-3.5 py-2 text-[13px] font-medium text-ink-soft transition-all duration-150 hover:-translate-y-0.5 hover:border-accent-border hover:bg-accent-tint hover:text-accent focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
          >
            {preset.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export function LoadingStatePanel({ isSlow }: { isSlow: boolean }) {
  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <p className="text-[14px] font-medium text-ink">
          Asking three models and checking drug labels…
        </p>
        {isSlow && (
          <p className="text-[13.5px] text-muted">
            The server may be waking up. This can take up to a minute on the
            first request.
          </p>
        )}
      </div>

      {[0, 1, 2].map((item) => (
        <div
          key={item}
          aria-hidden="true"
          className="rounded-[14px] border border-hairline bg-surface p-5 sm:p-6"
        >
          <div className="flex items-center justify-between gap-4">
            <div className="skeleton-shimmer h-5 w-44 rounded-md" />
            <div className="skeleton-shimmer h-5 w-20 rounded-full" />
          </div>
          <div className="mt-3 flex gap-2">
            <div className="skeleton-shimmer h-5 w-28 rounded-full" />
            <div className="skeleton-shimmer h-5 w-32 rounded-full" />
          </div>
          <div className="mt-4 space-y-2">
            <div className="skeleton-shimmer h-4 w-full rounded" />
            <div className="skeleton-shimmer h-4 w-5/6 rounded" />
          </div>
          <div className="mt-4 space-y-2 border-l-2 border-hairline pl-3.5">
            <div className="skeleton-shimmer h-3 w-16 rounded" />
            <div className="skeleton-shimmer h-4 w-4/5 rounded" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function ErrorStatePanel({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-[14px] border border-hairline bg-surface p-6 sm:p-8"
    >
      <div className="flex items-start gap-3">
        <ShieldAlert
          className="mt-0.5 h-5 w-5 shrink-0 text-severe-text"
          aria-hidden="true"
        />
        <div>
          <h2 className="text-[16px] font-medium text-severe-text">
            We couldn&apos;t complete the check.
          </h2>
          <p className="mt-1 text-[14px] leading-[1.6] text-muted">
            {message}
          </p>
          <button
            type="button"
            onClick={onRetry}
            className="mt-4 inline-flex min-h-[44px] items-center rounded-[10px] border border-hairline-strong bg-transparent px-4 py-2 text-[14px] font-medium text-ink transition-colors duration-150 hover:bg-accent-tint focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
          >
            Try again
          </button>
        </div>
      </div>
    </div>
  );
}

export function NoInteractionsPanel() {
  return (
    <div className="rounded-[14px] border border-hairline bg-surface p-6 text-ink-soft">
      <div className="flex items-start gap-3">
        <CheckCircle2
          className="mt-0.5 h-5 w-5 shrink-0 text-muted"
          aria-hidden="true"
        />
        <p className="text-[15px] leading-[1.6]">
          No interactions were found between these medicines in our sources.
          This doesn&apos;t guarantee they are safe. Please confirm with a
          pharmacist.
        </p>
      </div>
    </div>
  );
}
