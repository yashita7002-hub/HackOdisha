import { AccuracyView } from "../../src/components/AccuracyView";
import { Disclaimer } from "../../src/components/Disclaimer";
import { Header } from "../../src/components/Header";

export default function AccuracyPage() {
  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <Header activePath="/accuracy" />

      <main className="mx-auto w-full max-w-[1040px] flex-1 px-4 py-8 sm:px-6 sm:py-12">
        <AccuracyView />
      </main>

      <Disclaimer />
    </div>
  );
}
