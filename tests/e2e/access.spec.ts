import { test, expect } from "@playwright/test";
test("protects a direct incident link", async ({ page }) => {
  await page.goto("/app/incidents/INC-0001");
  await expect(page).toHaveURL(/login/);
  await expect(page.getByLabel("Password")).toBeVisible();
});
test("mobile public routes", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of ["/", "/methodology", "/about", "/login"]) {
    await page.goto(path);
    await expect(page.locator("h1")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(375);
  }
});
