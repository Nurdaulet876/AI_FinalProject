import type { ReactNode } from "react";

import type { Analysis } from "@/api/client";
import { ClauseRef, type Jump } from "@/components/ClauseRef";
import { GroundingBadge } from "@/components/GroundingBadge";
import { isVerified } from "@/lib/present";
import { unmask, type Mapping } from "@/lib/unmask";

type Props = { analysis: Analysis; mapping: Mapping; onJump: Jump };
type Row = { clause_id: string; quote: string; verified: boolean; title: string };

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mb-4">
      <h4 className="mb-2 text-[11.5px] font-semibold tracking-wider text-ink3 uppercase">{title}</h4>
      {children}
    </div>
  );
}

const ITEM = "mb-1.5 flex items-start gap-2.5 rounded-xl border bg-raised px-3 py-2.5 transition hover:border-line-hi";

export function OverviewTab({ analysis, mapping, onJump }: Props) {
  const show = (text: string) => unmask(text, mapping);
  const money = (value: number | null, currency: string | null) =>
    value === null ? "" : `: ${value.toLocaleString("ru-RU")} ${currency ?? ""}`;

  const sections: [string, Row[]][] = [
    ["Суммы", analysis.amounts.map((a) => ({ ...a, title: a.label + money(a.value, a.currency) }))],
    ["Сроки", analysis.deadlines.map((d) => ({ ...d, title: `${d.label}: ${d.value}` }))],
    ["Обязанности", analysis.obligations.map((o) => ({ ...o, title: `${o.party}: ${o.description}` }))],
    ["Стороны", analysis.parties.map((p) => ({ ...p, title: `${p.role}: ${p.name}` }))],
  ];
  const empty = analysis.conflicts.length === 0 && sections.every(([, rows]) => rows.length === 0);

  return (
    <>
      {empty && <p className="text-ink3">Модель не нашла в документе сторон, сумм, сроков и обязанностей.</p>}
      {analysis.conflicts.length > 0 && (
        <Section title="Противоречия">
          {analysis.conflicts.map((c, i) => (
            <div key={i} className={ITEM}>
              <div className="min-w-0 flex-1">
                <div className="font-medium">{show(c.description)}</div>
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <ClauseRef clauseId={c.clause_id} quote={c.quote} onJump={onJump} />
                  <span className="text-xs text-ink3">«{show(c.quote)}»</span>
                </div>
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                  <ClauseRef clauseId={c.other_clause_id} quote={c.other_quote} onJump={onJump} />
                  <span className="text-xs text-ink3">«{show(c.other_quote)}»</span>
                </div>
              </div>
              <GroundingBadge ok={isVerified(c)} />
            </div>
          ))}
        </Section>
      )}
      {sections.map(
        ([title, rows]) =>
          rows.length > 0 && (
            <Section key={title} title={title}>
              {rows.map((row, i) => (
                <div key={i} className={ITEM}>
                  <ClauseRef clauseId={row.clause_id} quote={row.quote} onJump={onJump} />
                  <div className="min-w-0 flex-1">
                    <div className="font-medium break-words">{show(row.title)}</div>
                    <div className="mt-0.5 truncate text-xs text-ink3">«{show(row.quote)}»</div>
                  </div>
                  <GroundingBadge ok={row.verified} />
                </div>
              ))}
            </Section>
          ),
      )}
    </>
  );
}
