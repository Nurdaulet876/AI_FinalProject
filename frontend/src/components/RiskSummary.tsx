import { useEffect, useState } from "react";

import type { DocumentDetail } from "@/api/client";
import { allItems, isHeading, isVerified, plural, riskLevel, summarize } from "@/lib/present";

const CIRCLE = 2 * Math.PI * 52;

export function RiskSummary({ document, name }: { document: DocumentDetail; name: string }) {
  const { analysis, clauses, risk_score: score } = document;
  const level = riskLevel(score);
  const items = allItems(analysis);

  // Кольцо сначала пустое, затем заполняется переходом CSS.
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setShown(score));
    return () => cancelAnimationFrame(frame);
  }, [score]);

  const high = analysis.risks.filter((r) => r.severity === "high").length;
  const total = analysis.risks.length;
  const conflicts = analysis.conflicts.length;
  const stats: [string | number, string][] = [
    [high, plural(high, "серьёзный риск", "серьёзных риска", "серьёзных рисков")],
    [total, plural(total, "риск всего", "риска всего", "рисков всего")],
    [conflicts, plural(conflicts, "противоречие", "противоречия", "противоречий")],
    [`${items.filter(isVerified).length}/${items.length}`, "цитат подтверждено"],
    [clauses.filter((c) => !isHeading(c)).length, "пунктов"],
  ];

  return (
    <section className="animate-up mb-4 grid grid-cols-[auto_1fr] items-center gap-7 rounded-[20px] border bg-surface px-6 py-6 shadow-glow max-[980px]:grid-cols-1">
      <div className="relative size-[120px]" role="img" aria-label={`Оценка риска ${score} из 100`}>
        <svg width="120" height="120" className="-rotate-90">
          <circle cx="60" cy="60" r="52" fill="none" stroke="var(--line)" strokeWidth="9" />
          <circle
            cx="60"
            cy="60"
            r="52"
            fill="none"
            stroke={level.color}
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={CIRCLE}
            strokeDashoffset={CIRCLE * (1 - shown / 100)}
            className="transition-[stroke-dashoffset] duration-1000 ease-[cubic-bezier(.2,.8,.2,1)]"
          />
        </svg>
        <div className="absolute inset-0 grid place-content-center text-center">
          <b className="text-3xl leading-none tracking-tight">{score}</b>
          <small className="mt-1 text-[11px] text-ink3">из 100</small>
        </div>
      </div>
      <div className="min-w-0">
        <div className="font-mono text-xs tracking-wider uppercase" style={{ color: level.color }}>
          ● {level.label}
        </div>
        <h2 className="mt-1 mb-2 truncate text-[22px] font-semibold tracking-tight">{name}</h2>
        <p className="mb-3.5 max-w-[820px] text-ink2">{summarize(analysis)}</p>
        <div className="flex flex-wrap gap-2.5">
          {stats.map(([value, label], i) => (
            <span key={i} className="rounded-[10px] border bg-raised px-3 py-2 text-[12.5px] text-ink2">
              <b className="mr-1 text-[15px] text-ink">{value}</b>
              {label}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
