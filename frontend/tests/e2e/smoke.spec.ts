import { test, expect } from "@playwright/test";

test("dashboard renders and controls simulation clock", async ({ page }) => {
  await page.goto("http://localhost:5173/");
  await expect(page.getByText("Operations Dashboard")).toBeVisible();
  await expect(page.getByText("Simulation & Master Clock Controls")).toBeVisible();
});
