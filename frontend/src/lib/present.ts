import type { Analysis, Clause, Risk } from "@/api/client";

export const CATEGORY_TITLES: Record<Risk["categories"][number], string> = {
  non_refundable: "Невозвратный платёж",
  hidden_fee: "Дополнительный платёж",
  unilateral_change: "Одностороннее изменение условий",
  unequal_termination: "Неравные права на расторжение",
  auto_renewal: "Автоматическое продление",
  penalty: "Штрафные санкции",
  vague_term: "Нечёткая формулировка",
};

export const riskLevel = (score: number) =>
  score >= 60
    ? { label: "Высокий риск", color: "var(--bad)" }
    : score >= 30
      ? { label: "Средний риск", color: "var(--warn)" }
      : { label: "Низкий риск", color: "var(--good)" };

export function plural(n: number, one: string, few: string, many: string): string {
  const m = n % 10;
  const h = n % 100;
  return m === 1 && h !== 11 ? one : m >= 2 && m <= 4 && (h < 12 || h > 14) ? few : many;
}

export function allItems(a: Analysis) {
  return [...a.parties, ...a.amounts, ...a.deadlines, ...a.obligations, ...a.risks, ...a.conflicts];
}

export function isVerified(item: ReturnType<typeof allItems>[number]): boolean {
  return "other_verified" in item ? item.verified && item.other_verified : item.verified;
}

/** Заголовок раздела: номер без точки и короткая строка без конца предложения. */
export function isHeading({ clause_id, text }: Clause): boolean {
  return /^\d+(#\d+)?$/.test(clause_id) && text.length < 60 && !/[.;\n]/.test(text);
}

/** Сводка из самих результатов анализа: API не присылает текстового резюме. */
export function summarize(a: Analysis): string {
  if (a.risks.length === 0) {
    return "Рискованных пунктов не найдено. Это не гарантия, что их нет: прочитайте договор целиком.";
  }
  const titles = [...a.risks]
    .sort((x, y) => Number(y.severity === "high") - Number(x.severity === "high"))
    .flatMap((risk) => risk.categories.map((category) => CATEGORY_TITLES[category].toLowerCase()));
  return `На что обратить внимание: ${[...new Set(titles)].join(", ")}.`;
}
