// @vitest-environment jsdom
import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "@/App";
import { createQueryClient } from "@/lib/session";
import { loadSecrets, saveSecrets } from "@/lib/unmask";

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

const show = (path: string, respond: (url: string) => Response) => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => respond(url)));
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

const unauthorized = () => Response.json({ detail: "Unauthorized" }, { status: 401 });
const me = { id: "u", email: "anna@example.com" };
const summary = (id: string, over: object) => ({
  id,
  name: "Документ.txt",
  created_at: "2026-12-20T10:00:00Z",
  expires_at: "2026-12-21T10:00:00Z",
  risk_score: 72,
  risk_count: 4,
  doc_type: "rent",
  ...over,
});

describe("защищённые страницы", () => {
  it.each(["/", "/documents", "/documents/abc", "/compare", "/quality", "/settings"])("%s без входа ведёт на вход", async (path) => {
    show(path, unauthorized);
    expect(await screen.findByRole("heading", { name: "Вход" })).toBeTruthy();
  });

  it("приватность открыта без входа", async () => {
    show("/privacy", unauthorized);
    expect(await screen.findByRole("heading", { name: "Приватность" })).toBeTruthy();
  });

  it("неверный пароль показывает ошибку, верный открывает страницу", async () => {
    let signedIn = false;
    let attempts = 0;
    show("/documents", (url) => {
      if (url.endsWith("/users/me")) return signedIn ? Response.json(me) : unauthorized();
      if (url.endsWith("/auth/login")) {
        if (++attempts === 1) return Response.json({ detail: "LOGIN_BAD_CREDENTIALS" }, { status: 400 });
        signedIn = true;
        return new Response(null, { status: 204 });
      }
      return Response.json([]);
    });
    fireEvent.change(await screen.findByLabelText("Email"), { target: { value: me.email } });
    fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: "password-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Войти" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Неверный email или пароль");

    fireEvent.click(screen.getByRole("button", { name: "Войти" }));
    expect(await screen.findByText("Здесь пока нет документов.")).toBeTruthy();
  });

  it("вход, истёкший до открытия страницы, стирает таблицы соответствий", async () => {
    saveSecrets("a", { name: "a.txt", mapping: {} });
    show("/documents", unauthorized);
    expect(await screen.findByRole("heading", { name: "Вход" })).toBeTruthy();
    expect(loadSecrets("a")).toBeNull();
  });

  it("истёкший вход стирает таблицы соответствий", async () => {
    saveSecrets("a", { name: "a.txt", mapping: {} });
    show("/documents", (url) => (url.endsWith("/users/me") ? Response.json(me) : unauthorized()));
    expect(await screen.findByRole("heading", { name: "Вход" })).toBeTruthy();
    expect(loadSecrets("a")).toBeNull();
  });
});

describe("история документов", () => {
  const respond = (url: string) =>
    Response.json(
      url.endsWith("/users/me")
        ? me
        : [summary("a", {}), summary("b", { risk_score: 7, risk_count: 1, doc_type: "invoice" })],
    );

  it("ищет по названию и типу и фильтрует по уровню риска", async () => {
    saveSecrets("a", { name: "Квартира.txt", mapping: {} });
    show("/documents", respond);
    expect(await screen.findByText("Квартира.txt")).toBeTruthy();
    expect(screen.getByText("4 риска")).toBeTruthy();

    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "счёт" } });
    expect(screen.queryByText("Квартира.txt")).toBeNull();
    expect(screen.getByText("1 риск")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Высокий" }));
    expect(screen.getByText("Ничего не найдено.")).toBeTruthy();
  });

  it("пустая история предлагает загрузить договор", async () => {
    show("/documents", (url) => Response.json(url.endsWith("/users/me") ? me : []));
    expect(await screen.findByRole("link", { name: "Загрузить договор" })).toBeTruthy();
  });
});
