const DISCLAIMER_TEXT =
  "This tool provides decision support only and is not medical advice. Always consult a doctor or pharmacist.";

export function Disclaimer() {
  return (
    <>
      <footer className="mt-auto border-t border-[#E3DFD7] bg-[#F7F5F0] pb-20 sm:pb-8">
        <div className="mx-auto max-w-[720px] px-4 py-6 sm:px-6">
          <p className="text-[13px] leading-[1.6] text-[#575C63]">
            {DISCLAIMER_TEXT}
          </p>
        </div>
      </footer>

      <div
        role="note"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-[#E3DFD7] bg-[#F7F5F0]/95 px-4 py-2.5 backdrop-blur-xs sm:hidden"
      >
        <p className="text-center text-[11.5px] leading-snug text-[#575C63]">
          {DISCLAIMER_TEXT}
        </p>
      </div>
    </>
  );
}
