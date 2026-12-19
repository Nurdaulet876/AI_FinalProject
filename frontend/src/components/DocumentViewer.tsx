import { useEffect, useRef, useState } from "react";

import type { Clause } from "@/api/client";
import { findQuote } from "@/lib/highlight";
import { isHeading } from "@/lib/present";
import { unmask, type Mapping } from "@/lib/unmask";

/** nonce меняется при каждом клике, чтобы повторный переход тоже прокручивал. */
export type Highlight = { clauseId: string; quote: string; nonce: number };

type Props = {
  clauses: Clause[];
  risky: Set<string>;
  mapping: Mapping;
  highlight: Highlight | null;
};

export function DocumentViewer({ clauses, risky, mapping, highlight }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const rows = useRef(new Map<string, HTMLDivElement>());
  const [flash, setFlash] = useState<string | null>(null);

  useEffect(() => {
    if (!highlight) return;
    const row = rows.current.get(highlight.clauseId);
    const container = box.current;
    if (!row || !container) return;
    if (window.innerWidth < 980) {
      row.scrollIntoView({ behavior: "smooth", block: "center" });
    } else {
      container.scrollTo({ top: row.offsetTop - container.clientHeight / 3, behavior: "smooth" });
    }
    setFlash(highlight.clauseId);
    const timer = setTimeout(() => setFlash(null), 1800);
    return () => clearTimeout(timer);
  }, [highlight]);

  const render = ({ clause_id, text }: Clause) => {
    const range = highlight?.clauseId === clause_id ? findQuote(text, highlight.quote) : null;
    if (!range) return unmask(text, mapping);
    const [start, end] = range;
    return (
      <>
        {unmask(text.slice(0, start), mapping)}
        <mark>{unmask(text.slice(start, end), mapping)}</mark>
        {unmask(text.slice(end), mapping)}
      </>
    );
  };

  return (
    <section className="overflow-hidden rounded-[20px] border bg-surface shadow-glow">
      <div className="flex items-center gap-2.5 border-b px-4 py-3.5">
        <span className="text-[13.5px] font-semibold">Текст документа</span>
        <span className="ml-auto text-xs text-ink3">нажмите «п. X», чтобы перейти</span>
      </div>
      <div ref={box} className="relative max-h-[calc(100vh-330px)] min-h-[420px] overflow-auto px-4 pt-3.5 pb-5 max-[980px]:max-h-none">
        {clauses.map((clause) => {
          const heading = isHeading(clause);
          return (
            <div
              key={clause.clause_id}
              data-clause={clause.clause_id}
              ref={(node) => {
                if (node) rows.current.set(clause.clause_id, node);
                else rows.current.delete(clause.clause_id);
              }}
              className={`flex gap-3 rounded-[10px] px-2.5 py-1.5 text-[13.5px] transition-colors duration-500 ${
                heading ? "mt-3 text-[13px] font-semibold text-ink" : risky.has(clause.clause_id) ? "text-ink" : "text-ink2"
              } ${flash === clause.clause_id ? "bg-a1/15" : ""}`}
            >
              <span className={`min-w-[34px] pt-0.5 font-mono text-[11.5px] ${risky.has(clause.clause_id) ? "text-bad" : "text-ink3"}`}>
                {clause.clause_id}
              </span>
              <span className="min-w-0 break-words whitespace-pre-line">{render(clause)}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
