import { useEvalReport, type EvalReport } from "@/api/client";
import { ErrorState } from "@/components/ErrorState";

type Metric = EvalReport["metrics"][number];
type Cell = Metric["baseline"];

const MAIN = [
  "fields",
  "risk_precision",
  "risk_recall",
  "severity",
  "conflict_precision",
  "grounding",
  "chat_correct",
  "chat_clause",
  "refusal",
];

const percent = (cell: Cell) => (cell.value === null ? "—" : `${Math.round(cell.value * 100)}%`);
const title = (metric: Metric) => {
  const text = metric.label.replace(/^— /, "");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

function Card({ value, label, metric }: { value: string; label: string; metric?: Metric }) {
  const { baseline, pipeline } = metric ?? {};
  const delta =
    baseline?.value != null && pipeline?.value != null ? Math.round((pipeline.value - baseline.value) * 100) : null;
  return (
    <div className="rounded-xl border bg-raised p-3">
      <b className="block text-[22px] leading-tight">{value}</b>
      <span className="text-[11.5px] text-ink3">{label}</span>
      {delta !== null && delta !== 0 && (
        <div className={`text-[11.5px] ${delta > 0 ? "text-good" : "text-bad"}`}>
          {delta > 0 ? "+" : "−"}
          {Math.abs(delta)} п.п.
        </div>
      )}
    </div>
  );
}

function Row({ metric }: { metric: Metric }) {
  return (
    <div className="mb-3">
      <div className="mb-1 flex justify-between gap-3 text-[12.5px]">
        <span>{title(metric)}</span>
        <span className="whitespace-nowrap text-ink3">
          {percent(metric.baseline)} → <b className="text-ink">{percent(metric.pipeline)}</b>
        </span>
      </div>
      {[metric.baseline, metric.pipeline].map((cell, i) => (
        <div key={i} className="mb-0.5 h-1.5 overflow-hidden rounded-full bg-line">
          <i className={`block h-full rounded-full ${i ? "bg-grad" : "bg-ink3"}`} style={{ width: `${(cell.value ?? 0) * 100}%` }} />
        </div>
      ))}
    </div>
  );
}

export function QualityReport() {
  const report = useEvalReport();
  if (report.isPending) return <p className="py-16 text-center text-ink3">Загружаю отчёт…</p>;
  if (report.isError) return <ErrorState message={report.error.message} onRetry={() => void report.refetch()} />;

  const { meta, metrics, judge } = report.data;
  const find = (key: string) => metrics.find((m) => m.key === key);
  const main = MAIN.map(find).filter((m) => m !== undefined);
  const rest = metrics.filter((m) => !MAIN.includes(m.key));
  const card = (key: string, label: string) => {
    const metric = find(key);
    return metric && <Card value={percent(metric.pipeline)} label={label} metric={metric} />;
  };

  return (
    <>
      <div className="mb-3.5 grid grid-cols-3 gap-2 max-sm:grid-cols-1">
        <Card value={String(meta.documents)} label="документов в наборе" />
        {card("grounding", "цитат подтверждено")}
        {card("chat_clause", "верных ссылок на пункт")}
      </div>
      <div className="mb-3 flex gap-4 text-[11.5px] text-ink3">
        <span className="flex items-center gap-1.5">
          <i className="size-2 rounded-sm bg-ink3" /> Baseline
        </span>
        <span className="flex items-center gap-1.5">
          <i className="bg-grad size-2 rounded-sm" /> Пайплайн
        </span>
      </div>
      {main.map((metric) => (
        <Row key={metric.key} metric={metric} />
      ))}
      <details className="mb-3">
        <summary className="cursor-pointer text-[12.5px] text-ink2">Остальные метрики и обезличивание</summary>
        <table className="mt-2 w-full text-[12px]">
          <thead className="text-ink3">
            <tr>
              <th className="py-1 text-left font-medium">Метрика</th>
              <th className="px-2 text-right font-medium">Baseline</th>
              <th className="text-right font-medium">Пайплайн</th>
            </tr>
          </thead>
          <tbody>
            {rest.map((m) => (
              <tr key={m.key} className="border-t">
                <td className="py-1">{title(m)}</td>
                <td className="px-2 text-right text-ink3">{percent(m.baseline)}</td>
                <td className="text-right">{percent(m.pipeline)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      <div className="rounded-[10px] border border-dashed border-line-hi p-3 text-xs text-ink3">
        <b className="text-ink2">Baseline</b>: весь документ одним промптом, без схемы, сегментации и RAG. Модель{" "}
        {meta.model}, {new Date(meta.date).toLocaleDateString("ru-RU")}, синтетический набор: {meta.documents} документов,{" "}
        {meta.questions} вопросов. Ответы чата оценивает LLM-судья (вручную проверено {judge.checked}, совпало{" "}
        {judge.agreed}). Исправления подбирались по этому же набору, поэтому на новых документах качество может быть ниже.
      </div>
    </>
  );
}
