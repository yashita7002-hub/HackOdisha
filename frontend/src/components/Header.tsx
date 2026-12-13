import Link from "next/link";
import { ArrowUpRight, Plus } from "lucide-react";

interface HeaderProps {
  activePath?: "/" | "/accuracy";
}

export function Header({ activePath = "/" }: HeaderProps) {
  return (
    <header className="sticky top-0 z-20 w-full border-b border-hairline/80 bg-bg/85 backdrop-blur-xl">
      <div className="mx-auto flex h-[72px] max-w-[1080px] items-center justify-between px-4 sm:px-6">
        <Link
          href="/"
          className="inline-flex min-h-[44px] items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
        >
          <span className="flex h-10 w-10 items-center justify-center rounded-[14px] bg-accent text-on-accent shadow-sm shadow-accent/20">
            <Plus className="h-6 w-6" strokeWidth={2.5} aria-hidden="true" />
          </span>
          <span className="flex flex-col">
            <span className="font-serif text-[25px] leading-none tracking-tight text-ink">
              MediCheck
            </span>
            <span className="mt-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
              Clarity for every combination
            </span>
          </span>
        </Link>

        <nav aria-label="Primary">
          <Link
            href={activePath === "/accuracy" ? "/" : "/accuracy"}
            className="inline-flex min-h-[42px] items-center gap-1.5 rounded-full border border-hairline bg-surface/80 px-4 text-[13px] font-semibold text-ink-soft transition-colors duration-150 hover:border-accent-border hover:bg-accent-tint hover:text-accent focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
          >
            {activePath === "/accuracy" ? "Checker" : "Accuracy & Metrics"}
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </nav>
      </div>
    </header>
  );
}
