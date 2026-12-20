// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { QualityPage } from "@/pages/QualityPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <QualityPage />
    </QueryClientProvider>,
  );

const cell = (value: number | null) => ({ value, num: 0, den: 0 });
const report = {
  meta: { model: "test-model", documents: 18, questions: 38, date: "2026-12-20T12:00:00Z" },
  metrics: [
    { key: "severity", label: "— серьёзность у найденных", baseline: cell(0.73), pipeline: cell(0.87) },
    { key: "grounding", label: "Grounding", baseline: cell(null), pipeline: cell(1) },
  ],
  judge: { checked: 22, agreed: 20 },
};

describe("страница качества", () => {
  it("показывает цифры из отчёта", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json(report)));
    show();
    expect(await screen.findByText("Серьёзность у найденных")).toBeTruthy();
    expect(screen.getByText("87%")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Качество системы на тестовом наборе (18 синтетических договоров), а не оценка конкретного документа",
    );
    expect(screen.getByText("Модель test-model, прогон 20.12.2026")).toBeTruthy();
  });

  it("без отчёта показывает причину и повторяет запрос", async () => {
    const fetch = vi.fn(async () => Response.json({ detail: "Отчёта ещё нет" }, { status: 404 }));
    vi.stubGlobal("fetch", fetch);
    show();
    expect(await screen.findByText("Отчёта ещё нет")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Повторить" }));
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  });
});
