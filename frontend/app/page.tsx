import { Suspense } from "react";
import { MediCheckClient } from "../src/components/MediCheckClient";

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#F7F5F0]" aria-busy="true" />
      }
    >
      <MediCheckClient />
    </Suspense>
  );
}
