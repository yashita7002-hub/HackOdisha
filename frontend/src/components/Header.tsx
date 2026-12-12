import Link from "next/link";

interface HeaderProps {
  activePath?: "/" | "/accuracy";
}

export function Header({ activePath = "/" }: HeaderProps) {
  return (
    <header className="w-full border-b border-hairline bg-bg">
      <div className="mx-auto flex h-16 max-w-[720px] items-center justify-between px-4 sm:px-6">
        <Link
          href="/"
          className="inline-flex min-h-[44px] items-center font-serif text-[26px] tracking-tight text-ink focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
        >
          MediCheck
        </Link>

        <nav aria-label="Primary">
          {activePath === "/accuracy" ? (
            <Link
              href="/"
              className="inline-flex min-h-[44px] items-center px-2 text-[14px] font-medium text-accent underline-offset-4 transition-colors duration-150 hover:underline focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
            >
              Checker
            </Link>
          ) : (
            <Link
              href="/accuracy"
              className="inline-flex min-h-[44px] items-center px-2 text-[14px] font-medium text-accent underline-offset-4 transition-colors duration-150 hover:underline focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2"
            >
              Accuracy &amp; Metrics
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
