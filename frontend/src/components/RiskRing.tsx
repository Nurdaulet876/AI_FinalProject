import { useEffect, useState } from "react";

import { riskLevel } from "@/lib/present";

const RADIUS = 52;
const CIRCLE = 2 * Math.PI * RADIUS;

export function RiskRing({ score, size = 120 }: { score: number; size?: number }) {
  const level = riskLevel(score);
  // Кольцо сначала пустое, затем заполняется переходом CSS.
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setShown(score));
    return () => cancelAnimationFrame(frame);
  }, [score]);

  const small = size < 80;
  return (
    <div className="relative flex-none" style={{ width: size, height: size }} role="img" aria-label={`Оценка риска ${score} из 100`}>
      <svg width={size} height={size} viewBox="0 0 120 120" className="-rotate-90">
        <circle cx="60" cy="60" r={RADIUS} fill="none" stroke="var(--line)" strokeWidth="9" />
        <circle
          cx="60"
          cy="60"
          r={RADIUS}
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
        <b className={small ? "text-base leading-none" : "text-3xl leading-none tracking-tight"}>{score}</b>
        {!small && <small className="mt-1 text-[11px] text-ink3">из 100</small>}
      </div>
    </div>
  );
}
