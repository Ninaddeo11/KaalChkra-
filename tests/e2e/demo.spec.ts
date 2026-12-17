import { test, expect } from "@playwright/test";
test("LAB-7 investigation", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (e) => {
    if (e.type() === "error") errors.push(e.text());
  });
  await page.goto("/");
  await page.screenshot({ path: "test-results/home.png" });
  await page.getByText("Enter command centre").click();
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill("local-demo");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByText("Temporal Intelligence Command Centre"),
  ).toBeVisible();
  const go = async (name: string) =>
    page.locator(".sidebar").getByTitle(name, { exact: true }).click();
  await go("simulator");
  await page.getByText("Run scenario").click();
  await expect(page.getByText("Complete • Synthetic activity")).toBeVisible({
    timeout: 20000,
  });
  await go("graph");
  await expect(page.locator("canvas").first()).toBeVisible();
  await page.screenshot({ path: "test-results/graph.png" });
  await page.getByText("Table", { exact: true }).click();
  await page.locator(".limited button").first().click();
  await expect(page.locator(".drawer")).toBeVisible();
  await page.getByLabel("Close", { exact: true }).click();
  await go("incidents");
  await page.getByText("LAB-7 CLONED BADGE").click();
  await expect(page).toHaveURL(/INC-0001/);
  await page.locator(".chip").first().click();
  await page.locator("details details summary").first().click();
  await expect(page.locator("pre").first()).toContainText("raw_evidence");
  await go("timeline");
  await page.getByText("Play", { exact: true }).click();
  await page.getByText("Pause", { exact: true }).click();
  await go("predictions");
  await page.locator("summary").first().click();
  await expect(page.getByText(/Unusual access/)).toBeVisible();
  await go("reports");
  const download = page.waitForEvent("download");
  await page.getByText("PDF ↓").click();
  expect((await download).suggestedFilename()).toContain(".pdf");
  for (const p of ["intelligence", "events", "audit", "settings"]) await go(p);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/app/graph");
  await expect(page.locator(".canvas")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  expect(errors).toEqual([]);
});
