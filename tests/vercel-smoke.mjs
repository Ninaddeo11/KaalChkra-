// Run against a local Vercel development server with a seeded demo database.
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const port = Number(process.env.VERCEL_TEST_PORT || 3000);
const baseURL = "http://127.0.0.1:" + port;
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
try {
  const page = await browser.newPage({ baseURL });
  page.on("pageerror", error => console.error(error.message));
  const health = await page.request.get("/v1/readyz");
  assert.equal((await health.json()).status, "ok");
  await page.goto("/login");
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill(process.env.ADMIN_PASSWORD || "local-demo");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByText("Temporal Intelligence Command Centre").waitFor();
  await page.goto("/app/graph");
  await page.locator("canvas").first().waitFor();
  await page.getByText(/Stream online/).waitFor({ timeout: 8000 });
  console.log("API, sign-in, React deep link, graph and WebSocket passed");
} finally {
  await browser.close();
}
