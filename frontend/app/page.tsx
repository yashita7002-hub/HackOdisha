import { Suspense } from "react";
import { MediCheckClient } from "../src/components/MediCheckClient";

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#FAFAF8]" aria-busy="true" />
      }
    >
      <MediCheckClient />
    </Suspense>
  );
}
