import { useState } from "react";

import { type ClauseChange, type Comparison, type RiskChange, useCompare } from "@/api/client";
import { DropZone } from "@/components/DropZone";
import { GroundingBadge } from "@/components/GroundingBadge";
import { RiskRing } from "@/components/RiskRing";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { CATEGORY_TITLES } from "@/lib/present";
import { SAMPLE_TEXT, SAMPLE_TEXT_V2 } from "@/lib/sample";
import { type Mapping, unmask } from "@/lib/unmask";

const textFile = (text: string, name: string) => new File([text], name, { type: "text/plain" });

const CHANGE_TITLES: Record<ClauseChange["kind"], string> = { changed: "Изменён", added: "Добавлен", removed: "Удалён" };

const RISK_GROUPS: [RiskChange["kind"], string, string][] = [
  ["appeared", "Появились", "text-bad"],
  ["disappeared", "Исчезли", "text-good"],
  ["changed", "Изменились", "text-warn"],
];

const clauseTitle = (oldId: string | null, newId: string | null) =>
  oldId && newId && oldId !== newId ? `п. ${oldId} → п. ${newId}` : `п. ${newId ?? oldId}`;

export function ComparePage() {
  const [consent, setConsent] = useState(false);
  const [oldFile, setOldFile] = useState<File | null>(null);
  const [newFile, setNewFile] = useState<File | null>(null);
  const compare = useCompare();

  const run = (first: File, second: File) => compare.mutate({ oldFile: first, newFile: second, consent });
  const choose = (set: (file: File) => void) => (file: File) => {
    set(file);
    compare.reset(); // прежний результат относится к другим файлам
  };

  return (
    <section className="py-6">
      <h1 className="mb-1 text-2xl font-semibold tracking-tight">Сравнить две версии</h1>
      <p className="mb-4 text-[13.5px] text-ink2">
        Обе версии обезличиваются до анализа. Результат не сохраняется: уйдёте со страницы — он пропадёт.
      </p>

      <label className="mb-4 flex items-start gap-2.5 text-[13px] text-ink2">
        <Checkbox className="mt-0.5" checked={consent} onCheckedChange={(v) => setConsent(v === true)} />
        <span>
          Понимаю, что обезличенный текст анализируется внешними ИИ-сервисами (Anthropic, Google). Я не загружаю документы, которые нельзя
          показывать третьим лицам.
        </span>
      </label>

      <div className="grid grid-cols-2 gap-4 max-sm:grid-cols-1">
        {(
          [
            ["Было", oldFile, setOldFile],
            ["Стало", newFile, setNewFile],
          ] as const
        ).map(([label, file, set]) => (
          <div key={label}>
            <h2 className="mb-2 text-sm font-semibold">{label}</h2>
            <DropZone
              title={file?.name ?? "Перетащите файл сюда"}
              hint={consent ? "PDF, DOCX, TXT · до 10 МБ" : "сначала отметьте согласие"}
              disabled={!consent || compare.isPending}
              onFile={choose(set)}
            />
          </div>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap gap-2.5">
        <Button
          size="lg"
          className="bg-grad"
          disabled={!consent || !oldFile || !newFile || compare.isPending}
          onClick={() => oldFile && newFile && run(oldFile, newFile)}
        >
          Сравнить
        </Button>
        <Button
          size="lg"
          variant="outline"
          disabled={!consent || compare.isPending}
          onClick={() => {
            const first = textFile(SAMPLE_TEXT, "Договор аренды, редакция 1.txt");
            const second = textFile(SAMPLE_TEXT_V2, "Договор аренды, редакция 2.txt");
            setOldFile(first);
            setNewFile(second);
            run(first, second);
          }}
        >
          Сравнить пример
        </Button>
      </div>

      {compare.isPending && (
        <p role="status" className="py-10 text-center text-ink3">
          Анализирую обе версии…
        </p>
      )}
      {compare.error && (
        <p role="alert" className="mt-4 text-[13px] text-bad">
          {compare.error.message}
        </p>
      )}
      {compare.data && <Result result={compare.data} />}
    </section>
  );
}

function Result({ result }: { result: Comparison }) {
  const { changes, mapping, old_score: before, new_score: after } = result;
  const delta = after - before;

  return (
    <div className="animate-up mt-6">
      <div className="mb-4 flex flex-wrap items-center gap-5 rounded-[20px] border bg-surface px-6 py-5 shadow-glow">
        <RiskRing score={before} />
        <span className="text-ink3">→</span>
        <RiskRing score={after} />
        <div>
          <b className={`text-lg ${delta > 0 ? "text-bad" : delta < 0 ? "text-good" : "text-ink"}`}>
            {delta > 0 ? `Риск вырос на ${delta}` : delta < 0 ? `Риск снизился на ${-delta}` : "Оценка риска не изменилась"}
          </b>
          <p className="text-[13px] text-ink2">
            Изменённых пунктов: {changes.length} · без изменений: {result.unchanged}
          </p>
        </div>
      </div>

      <div className="mb-5 grid grid-cols-3 gap-3 max-[980px]:grid-cols-1">
        {RISK_GROUPS.map(([kind, title, color]) => {
          const items = result.risk_changes.filter((r) => r.kind === kind);
          return (
            <section key={kind} aria-label={`Риски: ${title.toLowerCase()}`} className="rounded-[14px] border bg-surface p-4">
              <h2 className={`mb-2 text-sm font-semibold ${color}`}>
                {title} · {items.length}
              </h2>
              {items.map((item, i) => (
                <RiskLine key={i} item={item} mapping={mapping} />
              ))}
              {items.length === 0 && <p className="text-[13px] text-ink3">Нет.</p>}
            </section>
          );
        })}
      </div>

      <h2 className="mb-3 text-lg font-semibold">Изменения в пунктах</h2>
      {changes.length === 0 && <p className="text-ink3">Тексты пунктов совпадают.</p>}
      {changes.map((change) => (
        <Change key={change.change_id} change={change} mapping={mapping} />
      ))}
    </div>
  );
}

function RiskLine({ item, mapping }: { item: RiskChange; mapping: Mapping }) {
  const risk = item.new ?? item.old!;
  return (
    <div className="mb-2.5 text-[13px]">
      <div className="flex flex-wrap items-center gap-1.5">
        <b>{risk.categories.map((category) => CATEGORY_TITLES[category]).join(" · ")}</b>
        <span className="text-ink3">{clauseTitle(item.old_clause_id, item.new_clause_id)}</span>
        <GroundingBadge ok={risk.verified} />
      </div>
      <p className="text-ink2">{unmask(risk.explanation, mapping)}</p>
      <p className="text-xs text-ink3">«{unmask(risk.quote, mapping)}»</p>
    </div>
  );
}

/** Одна колонка «было» или «стало»: общие слова плюс подсвеченные свои. */
function Side({ label, change, kind, mapping }: { label: string; change: ClauseChange; kind: "removed" | "added"; mapping: Mapping }) {
  const exists = change.kind !== (kind === "removed" ? "added" : "removed");
  const mark = kind === "removed" ? "bg-bad-bg text-bad line-through" : "bg-good-bg text-good";
  return (
    <div className="rounded-[10px] border bg-raised p-3">
      <div className="mb-1 text-[11px] font-semibold tracking-wide text-ink3 uppercase">{label}</div>
      {exists ? (
        <p className="text-[13px] whitespace-pre-wrap">
          {change.segments
            .filter((s) => s.kind === "same" || s.kind === kind)
            .map((s, i) =>
              s.kind === "same" ? (
                <span key={i}>{unmask(s.text, mapping)}</span>
              ) : (
                <mark key={i} className={`rounded-sm ${mark}`}>
                  {unmask(s.text, mapping)}
                </mark>
              ),
            )}
        </p>
      ) : (
        <p className="text-[13px] text-ink3">Пункта нет.</p>
      )}
    </div>
  );
}

function Change({ change, mapping }: { change: ClauseChange; mapping: Mapping }) {
  return (
    <article className="mb-3 rounded-[14px] border bg-surface p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <b>{clauseTitle(change.old_clause_id, change.new_clause_id)}</b>
        <span className="rounded-md bg-raised px-1.5 py-0.5 text-[11px] text-ink2">{CHANGE_TITLES[change.kind]}</span>
        <span className="ml-auto">
          <GroundingBadge ok={change.verified} />
        </span>
      </div>
      <div className="mb-2.5 grid grid-cols-2 gap-2.5 max-sm:grid-cols-1">
        <Side label="Было" change={change} kind="removed" mapping={mapping} />
        <Side label="Стало" change={change} kind="added" mapping={mapping} />
      </div>
      {change.summary && <p className="text-[13.5px]">{unmask(change.summary, mapping)}</p>}
      {change.why_it_matters && <p className="text-[13px] text-ink2">{unmask(change.why_it_matters, mapping)}</p>}
      {[change.old_quote, change.new_quote].filter(Boolean).map((quote, i) => (
        <p key={i} className="mt-1 text-xs text-ink3">
          «{unmask(quote, mapping)}»
        </p>
      ))}
    </article>
  );
}
