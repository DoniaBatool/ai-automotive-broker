import { expect, type Page } from "@playwright/test"
import { E2E_ADMIN } from "../playwright.config"

export async function login(page: Page, next = "/pipeline") {
  await page.goto(`/login?next=${encodeURIComponent(next)}`)
  await page.getByLabel("Email").fill(E2E_ADMIN.email)
  await page.getByLabel("Password", { exact: true }).fill(E2E_ADMIN.password)
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(page).toHaveURL(new RegExp(next.replace(/[/?]/g, "\\$&")))
}

/** Submit the public form; returns the reference shown on the thank-you page. */
export async function submitIntake(page: Page, opts: { name: string; email: string; make: string; model: string }) {
  await page.goto("/request-a-quote")
  await page.getByLabel(/Full name/).fill(opts.name)
  await page.getByLabel(/^Email/).fill(opts.email)
  await page.getByLabel(/^Make/).fill(opts.make)
  await page.getByLabel(/^Model/).fill(opts.model)
  await page.getByLabel(/^Year/).fill("2024")
  await page.getByText("New", { exact: true }).click()
  await page.getByLabel(/I agree/).click()
  await page.getByRole("button", { name: "Request quotes" }).click()
  await expect(page).toHaveURL(/\/request-a-quote\/thanks\?ref=REQ-/)
  return (await page.getByTestId("reference").textContent())!.trim()
}
