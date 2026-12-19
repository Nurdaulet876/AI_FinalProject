// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { findQuote } from "./highlight";
import { loadSecrets, removeSecrets, saveSecrets, unmask } from "./unmask";

const cut = (clause: string, quote: string) => {
  const range = findQuote(clause, quote);
  return range && clause.slice(...range);
};

describe("unmask", () => {
  it("заменяет все вхождения и оставляет неизвестные метки", () => {
    expect(unmask("[ФИО_1] и [ФИО_1], [ИИН_1]", { "[ФИО_1]": "Тест" })).toBe("Тест и Тест, [ИИН_1]");
  });

  it("таблица живёт в sessionStorage и удаляется", () => {
    saveSecrets("doc", { name: "a.txt", mapping: { "[ФИО_1]": "Тест" } });
    expect(loadSecrets("doc")?.mapping["[ФИО_1]"]).toBe("Тест");
    removeSecrets("doc");
    expect(loadSecrets("doc")).toBeNull();
  });
});

describe("findQuote", () => {
  it("не различает регистр, ё/е, пробелы и кавычки", () => {
    expect(cut("Всё по  «Договору»\nаренды.", 'все по "договору" аренды')).toBe("Всё по  «Договору»\nаренды");
  });

  it("ищет только целые слова", () => {
    expect(findQuote("плата 250 000 тенге", "50 000 тенге")).toBeNull();
    expect(findQuote("250 000 и 50 000", "50 000")).toEqual([10, 16]);
  });

  it("не разрезает метку", () => {
    expect(cut("Арендатор [ФИО_1] платит", "ФИО_1] платит")).toBe("[ФИО_1] платит");
  });

  it("возвращает null, если цитаты нет", () => {
    expect(findQuote("текст пункта", "другое")).toBeNull();
    expect(findQuote("текст", "  ")).toBeNull();
  });
});
