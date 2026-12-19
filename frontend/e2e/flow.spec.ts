import { expect, test } from "@playwright/test";

test("пример → риски → вопрос в чате → удаление документа", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Попробовать на примере" }).click();

  await page.getByRole("tab", { name: /Риски/ }).click();
  await expect(page.getByRole("article").first()).toBeVisible();

  await page.getByRole("tab", { name: "Чат" }).click();
  await page.getByRole("button", { name: "Какая арендная плата в месяц?" }).click();
  const log = page.getByRole("log");
  await expect(log.getByText("Источники")).toBeVisible();
  await expect(log.getByRole("button", { name: /^п\. / }).first()).toBeVisible();

  await page.getByRole("button", { name: /Удалить документ/ }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: /Удалить/ }).click();
  await expect(page.getByRole("button", { name: "Попробовать на примере" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("Документ удалён");
  expect(await (await page.request.get("/api/documents")).json()).toEqual([]);
});
