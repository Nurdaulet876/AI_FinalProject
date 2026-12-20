import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test("регистрация → анализ → чат → удаление документа → сравнение → настройки → экспорт → удаление аккаунта", async ({ page }) => {
  await page.goto("/documents");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByRole("link", { name: "Регистрация" }).click();
  await page.getByLabel("Email").fill("e2e@example.com");
  await page.getByLabel("Пароль").fill("e2e-password-1");
  await page.getByRole("button", { name: "Создать аккаунт" }).click();
  // Возврат на страницу, с которой перенаправили на вход.
  await expect(page.getByText("Здесь пока нет документов.")).toBeVisible();

  await page.getByRole("link", { name: "Загрузить договор" }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Попробовать на примере" }).click();
  await expect(page).toHaveURL(/\/documents\/\w+$/);

  await page.getByRole("tab", { name: /Риски/ }).click();
  await expect(page.getByRole("article").first()).toBeVisible();

  await page.getByRole("tab", { name: "Чат" }).click();
  await page.getByRole("button", { name: "Какая арендная плата в месяц?" }).click();
  const log = page.getByRole("log");
  await expect(log.getByText("Источники")).toBeVisible();
  await expect(log.getByRole("button", { name: /^п\. / }).first()).toBeVisible();

  // Прямой переход по адресу: вход и таблица соответствий переживают перезагрузку вкладки.
  await page.reload();
  await expect(page.getByRole("heading", { name: "Договор аренды № 17-26.txt" })).toBeVisible();

  await page.getByRole("button", { name: /Удалить документ/ }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: /Удалить/ }).click();
  await expect(page.getByText("Здесь пока нет документов.")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("Документ удалён");
  expect(await (await page.request.get("/api/documents")).json()).toEqual([]);

  await page.getByRole("link", { name: "Сравнить" }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Сравнить пример" }).click();
  await expect(page.getByRole("heading", { name: "Изменения в пунктах" })).toBeVisible();
  await expect(page.locator("mark", { hasText: "280" }).first()).toBeVisible();
  expect(await (await page.request.get("/api/documents")).json()).toEqual([]);

  await page.getByRole("button", { name: "Меню пользователя" }).click();
  await page.getByRole("menuitem", { name: "Настройки" }).click();
  await page.getByRole("radio", { name: "7 дней" }).click();
  await expect(page.getByRole("radio", { name: "7 дней" })).toBeChecked();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Скачать JSON" }).click();
  const exported = JSON.parse(await readFile(await (await download).path(), "utf-8"));
  expect(exported).toMatchObject({ email: "e2e@example.com", retention_days: 7, documents: [] });

  await page.getByRole("button", { name: "Удалить аккаунт и все данные" }).click();
  const dialog = page.getByRole("alertdialog");
  await dialog.getByLabel("Пароль").fill("wrong-password");
  await dialog.getByRole("button", { name: "Удалить навсегда" }).click();
  await expect(dialog.getByRole("alert")).toHaveText("Неверный пароль");
  await dialog.getByLabel("Пароль").fill("e2e-password-1");
  await dialog.getByRole("button", { name: "Удалить навсегда" }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect((await page.request.get("/api/documents")).status()).toBe(401);

  await page.getByLabel("Email").fill("e2e@example.com");
  await page.getByLabel("Пароль").fill("e2e-password-1");
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Неверный email или пароль" })).toBeVisible();
});
