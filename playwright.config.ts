import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 90000,
  workers: 1,
  use: {
    channel: process.env.CHROME_CHANNEL,
    baseURL: "http://127.0.0.1:8000",
    viewport: { width: 1440, height: 900 },
  },
});
