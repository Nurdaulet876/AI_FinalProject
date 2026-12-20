// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChatTab } from "@/components/tabs/ChatTab";
import { loadChatMapping, mask, removeSecrets, saveSecrets } from "@/lib/unmask";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("mask", () => {
  const mapping = { "[ФИО_1]": "Ким", "[ТЕЛЕФОН_1]": "+7 (701) 123-45-67" };

  it("заменяет известные значения целиком, без учёта регистра", () => {
    expect(mask("ким, +7 (701) 123-45-67 и Акимат", mapping)).toBe("[ФИО_1], [ТЕЛЕФОН_1] и Акимат");
  });
});

describe("ChatTab", () => {
  it("отправляет вопрос с меткой, показывает ответ с настоящими значениями и источник", async () => {
    const history: object[] = [];
    const sent: string[] = [];
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      if (init?.method !== "POST") return Response.json(history);
      sent.push(JSON.parse(init.body as string).question);
      history.push(
        { role: "user", text: sent[0], found: true, citations: [] },
        {
          role: "bot",
          text: "Платит [ФИО_1], почта [EMAIL_1]",
          found: true,
          citations: [{ clause_id: "1.1", quote: "[ФИО_1] платит", verified: true }],
        },
      );
      return Response.json({ question: sent[0], mapping: { "[EMAIL_1]": "a@b.kz" }, reply: history[1] });
    });
    saveSecrets("doc", { name: "d.txt", mapping: { "[ФИО_1]": "Тестов" } });
    const onJump = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChatTab documentId="doc" mapping={{ "[ФИО_1]": "Тестов" }} sample={false} onJump={onJump} />
      </QueryClientProvider>,
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Платит ли Тестов?" } });
    fireEvent.submit(input.closest("form")!);

    await screen.findByText(/Платит Тестов, почта a@b\.kz/);
    expect(sent).toEqual(["Платит ли [ФИО_1]?"]);
    fireEvent.click(screen.getByRole("button", { name: "п. 1.1" }));
    expect(onJump).toHaveBeenCalledWith("1.1", "[ФИО_1] платит");

    removeSecrets("doc");
    expect(loadChatMapping("doc")).toEqual({});
  });

  it("при перегрузке показывает кнопку «Повторить», она отправляет тот же вопрос", async () => {
    const history: object[] = [];
    const sent: string[] = [];
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      if (init?.method !== "POST") return Response.json(history);
      sent.push(JSON.parse(init.body as string).question);
      if (sent.length === 1) return Response.json({ detail: "Сервис ИИ сейчас перегружен." }, { status: 503 });
      history.push({ role: "bot", text: "Ответ готов", found: true, citations: [] });
      return Response.json({ question: sent[1], mapping: {}, reply: history[0] });
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChatTab documentId="doc" mapping={{}} sample={false} onJump={vi.fn()} />
      </QueryClientProvider>,
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Какая пеня?" } });
    fireEvent.submit(input.closest("form")!);
    fireEvent.click(await screen.findByRole("button", { name: "Повторить" }));

    await screen.findByText("Ответ готов");
    expect(sent).toEqual(["Какая пеня?", "Какая пеня?"]);
    expect(screen.queryByRole("button", { name: "Повторить" })).toBeNull();
  });
});
