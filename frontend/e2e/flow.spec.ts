import { expect, test } from "@playwright/test";

test("регистрация → пример → риски → вопрос в чате → удаление документа → выход", async ({ page }) => {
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
  await page.getByRole("menuitem", { name: "Выйти" }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect((await page.request.get("/api/documents")).status()).toBe(401);
});
