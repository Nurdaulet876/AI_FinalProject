// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Risk } from "@/api/client";
import { Hero } from "@/components/Hero";
import { RisksTab } from "@/components/tabs/RisksTab";

afterEach(cleanup);

describe("согласие", () => {
  const sample = () => screen.getByRole("button", { name: "Попробовать на примере" }) as HTMLButtonElement;

  it("без согласия загрузка недоступна, и брошенный файл не принимается", () => {
    const onFile = vi.fn();
    render(<Hero consent={false} onConsentChange={() => {}} onFile={onFile} />);
    expect(sample().disabled).toBe(true);
    fireEvent.drop(screen.getByText("Перетащите файл сюда"), {
      dataTransfer: { files: [new File(["x"], "a.txt")] },
    });
    expect(onFile).not.toHaveBeenCalled();
  });

  it("с согласием пример отправляется файлом TXT", () => {
    const onFile = vi.fn();
    render(<Hero consent onConsentChange={() => {}} onFile={onFile} />);
    fireEvent.click(sample());
    expect(onFile.mock.calls[0][0].name).toMatch(/\.txt$/);
  });
});

describe("вкладка рисков", () => {
  const risk = (over: Partial<Risk>): Risk => ({
    clause_id: "1",
    quote: "цитата",
    verified: true,
    categories: ["penalty"],
    severity: "high",
    explanation: "",
    ...over,
  });
  const risks = [risk({ explanation: "первый [ФИО_1]" }), risk({ explanation: "второй", severity: "med", verified: false })];

  it("фильтрует и подставляет реальные значения", () => {
    const onJump = vi.fn();
    render(<RisksTab risks={risks} mapping={{ "[ФИО_1]": "Тестов Тест" }} onJump={onJump} />);
    expect(screen.queryByText("первый Тестов Тест")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Средние" }));
    expect(screen.queryByText("первый Тестов Тест")).toBeNull();
    expect(screen.queryByText("второй")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Не подтверждены" }));
    fireEvent.click(screen.getByRole("button", { name: "п. 1" }));
    expect(onJump).toHaveBeenCalledWith("1", "цитата");
  });
});
