import { QualityTab } from "@/components/tabs/QualityTab";

export function QualityPage() {
  return (
    <section className="mx-auto max-w-[900px] py-6">
      <h1 className="mb-4 text-2xl font-semibold tracking-tight">Качество анализа</h1>
      <div className="rounded-[20px] border bg-surface px-4 py-4 shadow-glow">
        <QualityTab />
      </div>
    </section>
  );
}
