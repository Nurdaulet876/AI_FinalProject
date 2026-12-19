import { Check } from "lucide-react";
import { useEffect, useState } from "react";

const STEPS = ["Извлечение текста", "Сегментация на пункты", "Анализ (structured output)", "Проверка цитат (grounding)"];
const ANALYSIS_STEP = 2;

/** API отвечает одним запросом: первые этапы идут по таймеру, анализ ждёт ответа. */
export function ProcessingScreen({ name }: { name: string }) {
  const [step, setStep] = useState(0);

  useEffect(() => {
    if (step >= ANALYSIS_STEP) return;
    const timer = setTimeout(() => setStep(step + 1), 450);
    return () => clearTimeout(timer);
  }, [step]);

  return (
    <div role="status" className="mx-auto my-[12vh] max-w-[520px] rounded-[20px] border bg-surface p-7 shadow-glow">
      <h3 className="mb-1 text-lg font-semibold">Анализирую документ</h3>
      <div className="mb-5 truncate text-[13px] text-ink3">{name}</div>
      {STEPS.map((label, i) => (
        <div
          key={label}
          className={`flex items-center gap-3 py-2.5 ${i < step ? "text-ink2" : i === step ? "font-medium text-ink" : "text-ink3"}`}
        >
          <span
            className={`grid size-[22px] flex-none place-items-center rounded-full border-[1.5px] ${
              i < step ? "border-transparent bg-good-bg text-good" : i === step ? "animate-spin border-a1 border-t-transparent" : "border-line-hi"
            }`}
          >
            {i < step && <Check className="size-3" />}
          </span>
          {label}
        </div>
      ))}
      <div className="mt-3.5 h-1 overflow-hidden rounded bg-line">
        <i className="bg-grad block h-full transition-[width] duration-500" style={{ width: `${(step / STEPS.length) * 100}%` }} />
      </div>
    </div>
  );
}
