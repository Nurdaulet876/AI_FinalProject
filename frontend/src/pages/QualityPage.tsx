import { useEvalReport } from "@/api/client";
import { QualityReport } from "@/components/QualityReport";

export function QualityPage() {
  // Тот же запрос, что и у отчёта ниже: TanStack Query выполнит его один раз.
  const meta = useEvalReport().data?.meta;

  return (
    <section className="mx-auto max-w-[900px] py-6">
      <h1 className="text-2xl font-semibold tracking-tight text-balance">
        Качество системы на тестовом наборе
        {meta ? ` (${meta.documents} синтетических договоров)` : ""}, а не оценка конкретного документа
      </h1>
      {meta && (
        <p className="mt-1.5 text-[13px] text-ink3">
          Модель {meta.model}, прогон {new Date(meta.date).toLocaleDateString("ru-RU")}
        </p>
      )}
      <div className="mt-4 rounded-[20px] border bg-surface px-4 py-4 shadow-glow">
        <QualityReport />
      </div>
    </section>
  );
}
