const DISCLAIMER_TEXT =
  "This tool provides decision support only and is not medical advice. Absence of evidence is not evidence of absence. Always consult a qualified doctor or pharmacist.";

export function Disclaimer() {
  return (
    <>
      <footer className="mt-auto border-t border-hairline bg-surface-sunk pb-24 sm:pb-8">
        <div className="mx-auto max-w-[720px] px-4 py-6 sm:px-6">
          <p className="whitespace-normal break-words text-[13px] leading-[1.6] text-ink-soft">
            {DISCLAIMER_TEXT}
          </p>
        </div>
      </footer>

      <div
        role="note"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-hairline bg-surface-sunk px-4 py-2.5 sm:hidden"
      >
        <p className="whitespace-normal break-words text-center text-[11.5px] leading-snug text-ink-soft">
          {DISCLAIMER_TEXT}
        </p>
      </div>
    </>
  );
}
