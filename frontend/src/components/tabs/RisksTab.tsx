import { useState } from "react";

import type { Risk } from "@/api/client";
import { ClauseRef, type Jump } from "@/components/ClauseRef";
import { GroundingBadge } from "@/components/GroundingBadge";
import { CATEGORY_TITLES } from "@/lib/present";
import { unmask, type Mapping } from "@/lib/unmask";

const FILTERS = [
  ["all", "Все", () => true],
  ["high", "Серьёзные", (r: Risk) => r.severity === "high"],
  ["med", "Средние", (r: Risk) => r.severity === "med"],
  ["unverified", "Не подтверждены", (r: Risk) => !r.verified],
] as const;

export function RisksTab({ risks, mapping, onJump }: { risks: Risk[]; mapping: Mapping; onJump: Jump }) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number][0]>("all");
  const matches = FILTERS.find(([key]) => key === filter)![2];
  const shown = risks.filter(matches);

  return (
    <>
      <div className="mb-3 flex flex-wrap gap-1.5">
        {FILTERS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={filter === key}
            onClick={() => setFilter(key)}
            className="rounded-full border px-3 py-1 text-xs text-ink2 aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-background"
          >
            {label}
          </button>
        ))}
      </div>
      {shown.map((risk, i) => {
        const high = risk.severity === "high";
        return (
          <article
            key={`${filter}-${i}`}
            className={`animate-up mb-2 rounded-[14px] border border-l-[3px] bg-raised p-3.5 ${high ? "border-l-bad" : "border-l-warn"}`}
            style={{ animationDelay: `${i * 40}ms` }}
          >
            <div className="mb-1 flex flex-wrap items-center gap-2">
              <span
                className={`rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold tracking-wide uppercase ${high ? "bg-bad-bg text-bad" : "bg-warn-bg text-warn"}`}
              >
                {high ? "высокий" : "средний"}
              </span>
              <span className="font-semibold">{risk.categories.map((category) => CATEGORY_TITLES[category]).join(" · ")}</span>
              <span className="ml-auto">
                <GroundingBadge ok={risk.verified} />
              </span>
            </div>
            <div className="text-[13px] text-ink2">{unmask(risk.explanation, mapping)}</div>
            <div className="mt-2 flex items-center gap-2">
              <ClauseRef clauseId={risk.clause_id} quote={risk.quote} onJump={onJump} />
              <span className="min-w-0 truncate text-xs text-ink3">«{unmask(risk.quote, mapping)}»</span>
            </div>
          </article>
        );
      })}
      {risks.length === 0 && <p className="mb-3 text-ink3">Модель не нашла в документе рискованных пунктов. Это не гарантия, что их нет.</p>}
      {risks.length > 0 && shown.length === 0 && (
        <div className="rounded-[10px] border border-dashed border-line-hi p-3 text-xs text-ink3">Ничего не найдено по этому фильтру.</div>
      )}
      <div className="mt-3 rounded-[10px] border border-dashed border-line-hi p-3 text-xs text-ink3">
        «Не подтверждено» означает, что модель привела цитату, которой нет в указанном пункте. Это ловит проверка цитат
        (grounding check), и такой риск не стоит принимать на веру.
      </div>
    </>
  );
}
