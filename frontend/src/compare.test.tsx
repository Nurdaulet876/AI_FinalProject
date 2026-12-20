// @vitest-environment jsdom
import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createQueryClient } from "@/lib/session";
import { ComparePage } from "@/pages/ComparePage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const result = {
  changes: [
    {
      change_id: "c1",
      kind: "changed",
      old_clause_id: "3.1",
      new_clause_id: "3.2",
      segments: [
        { kind: "same", text: "Платит [ФИО_1] " },
        { kind: "removed", text: "200" },
        { kind: "added", text: "300" },
      ],
      summary: "Плата выросла.",
      why_it_matters: "Платить больше.",
      old_quote: "200",
      new_quote: "300",
      verified: false,
    },
  ],
  risk_changes: [
    {
      kind: "appeared",
      old_clause_id: null,
      new_clause_id: "3.3",
      old: null,
      new: { clause_id: "3.3", quote: "комиссия", verified: true, categories: ["hidden_fee"], severity: "med", explanation: "Комиссия." },
    },
  ],
  old_score: 18,
  new_score: 25,
  unchanged: 4,
  mapping: { "[ФИО_1]": "Тестов Тест" },
};

const show = () => {
  const fetch = vi.fn(async () => Response.json(result));
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={createQueryClient()}>
      <ComparePage />
    </QueryClientProvider>,
  );
  return fetch;
};

const sample = () => screen.getByRole("button", { name: "Сравнить пример" }) as HTMLButtonElement;

describe("сравнение версий", () => {
  it("без согласия сравнить нельзя", () => {
    show();
    expect(sample().disabled).toBe(true);
  });

  it("показывает было/стало, разницу риска и подставляет имена", async () => {
    const fetch = show();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(sample());

    expect(await screen.findByText("Риск вырос на 7")).toBeTruthy();
    expect(screen.getByText("п. 3.1 → п. 3.2")).toBeTruthy();
    expect(screen.getAllByText("Платит Тестов Тест")).toHaveLength(2);
    expect([...document.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["200", "300"]);
    expect(within(screen.getByRole("region", { name: "Риски: появились" })).getByText("Дополнительный платёж")).toBeTruthy();
    expect(screen.getByText("⚠ не подтверждено")).toBeTruthy();
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
