import { useState } from "react";
import { Link } from "react-router";

import { type DocumentSummary, useDocuments } from "@/api/client";
import { ErrorState } from "@/components/ErrorState";
import { RiskRing } from "@/components/RiskRing";
import { Button } from "@/components/ui/button";
import { plural, riskLevel } from "@/lib/present";
import { loadSecrets } from "@/lib/unmask";

const TYPE_TITLES: Record<DocumentSummary["doc_type"], string> = {
  rent: "Аренда",
  service: "Услуги",
  invoice: "Счёт",
  other: "Другое",
};

const LEVELS = [
  ["all", "Все"],
  ["Высокий риск", "Высокий"],
  ["Средний риск", "Средний"],
  ["Низкий риск", "Низкий"],
] as const;

export function HistoryPage() {
  const list = useDocuments();
  const [query, setQuery] = useState("");
  const [level, setLevel] = useState<(typeof LEVELS)[number][0]>("all");

  if (list.isError) return <ErrorState message={list.error.message} onRetry={() => void list.refetch()} />;
  if (!list.data) return <p className="py-20 text-center text-ink3">Загружаю список…</p>;

  if (list.data.length === 0) {
    return (
      <section className="py-20 text-center">
        <p className="mb-4 text-ink2">Здесь пока нет документов.</p>
        <Button size="lg" className="bg-grad" asChild>
          <Link to="/">Загрузить договор</Link>
        </Button>
      </section>
    );
  }

  const needle = query.trim().toLocaleLowerCase("ru");
  const rows = list.data
    // Настоящее имя файла есть только в той вкладке, где его загружали.
    .map((d) => ({ ...d, name: loadSecrets(d.id)?.name ?? d.name }))
    .filter((d) => level === "all" || riskLevel(d.risk_score).label === level)
    .filter((d) => `${d.name} ${TYPE_TITLES[d.doc_type]}`.toLocaleLowerCase("ru").includes(needle));

  return (
    <section className="py-6">
      <h1 className="mb-4 text-2xl font-semibold tracking-tight">Документы</h1>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input
          type="search"
          aria-label="Поиск по названию и типу"
          placeholder="Поиск по названию и типу"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="h-9 min-w-60 flex-1 rounded-lg border bg-solid px-3 text-sm outline-none focus-visible:border-a1"
        />
        <div role="group" aria-label="Уровень риска" className="flex gap-1.5">
          {LEVELS.map(([value, label]) => (
            <Button key={value} variant="outline" aria-pressed={level === value} className="aria-pressed:border-a1! aria-pressed:bg-raised!" onClick={() => setLevel(value)}>
              {label}
            </Button>
          ))}
        </div>
      </div>
      {rows.length === 0 ? (
        <p className="py-10 text-center text-ink3">Ничего не найдено.</p>
      ) : (
        <ul className="grid gap-2.5">
          {rows.map((d) => (
            <li key={d.id}>
              <Link to={`/documents/${d.id}`} className="flex items-center gap-4 rounded-[14px] border bg-surface px-4 py-3 transition hover:border-line-hi">
                <RiskRing score={d.risk_score} size={52} />
                <span className="min-w-0 flex-1">
                  <b className="block truncate">{d.name}</b>
                  <span className="text-[12.5px] text-ink3">
                    {TYPE_TITLES[d.doc_type]} · {new Date(d.created_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}
                  </span>
                </span>
                <span className="flex-none text-[12.5px] text-ink2">
                  {d.risk_count} {plural(d.risk_count, "риск", "риска", "рисков")}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
