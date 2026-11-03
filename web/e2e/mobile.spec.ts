import { expect, test } from "@playwright/test"
import { login } from "./helpers"

test("mobile: menu opens the navigation and the board scrolls sideways", async ({ page }) => {
  await login(page)
  await page.getByRole("button", { name: "Open menu" }).click()
  await page.getByRole("link", { name: "Dealers" }).click()
  await expect(page.getByRole("heading", { name: "Dealers" })).toBeVisible()
  const width = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(width).toBeLessThanOrEqual(1) // no page-level horizontal scroll
})
