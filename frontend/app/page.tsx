import { Suspense } from "react";
import { MediCheckClient } from "../src/components/MediCheckClient";

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-bg" aria-busy="true" />
      }
    >
      <MediCheckClient />
    </Suspense>
  );
}
