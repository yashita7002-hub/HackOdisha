import Link from "next/link";

interface HeaderProps {
  activePath?: "/" | "/accuracy";
}

export function Header({ activePath = "/" }: HeaderProps) {
  return (
    <header className="w-full border-b border-[#E3DFD7] bg-[#F7F5F0]">
      <div className="mx-auto flex h-16 max-w-[720px] items-center justify-between px-4 sm:px-6">
        <Link
          href="/"
          className="inline-flex min-h-[44px] items-center font-serif text-[26px] tracking-tight text-[#181A1F] focus-visible:outline-2 focus-visible:outline-[#181A1F] focus-visible:outline-offset-2"
        >
          MediCheck
        </Link>

        <nav aria-label="Primary">
          {activePath === "/accuracy" ? (
            <Link
              href="/"
              className="inline-flex min-h-[44px] items-center px-2 text-[14px] text-[#575C63] transition-colors duration-150 hover:text-[#181A1F] focus-visible:outline-2 focus-visible:outline-[#181A1F] focus-visible:outline-offset-2"
            >
              Checker
            </Link>
          ) : (
            <Link
              href="/accuracy"
              className="inline-flex min-h-[44px] items-center px-2 text-[14px] text-[#575C63] transition-colors duration-150 hover:text-[#181A1F] focus-visible:outline-2 focus-visible:outline-[#181A1F] focus-visible:outline-offset-2"
            >
              Accuracy
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
