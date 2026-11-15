import { expect, test } from "@playwright/test"
import { login, submitIntake } from "./helpers"

test.describe("login", () => {
  test("admin pages redirect to login when there is no session", async ({ page }) => {
    await page.goto("/review")
    await expect(page).toHaveURL(/\/login\?next=%2Freview/)
  })

  test("wrong password shows an error; right password opens the requested page; logout ends the session", async ({ page }) => {
    await page.goto("/login")
    await page.getByLabel("Email").fill("e2e-admin@example.com")
    await page.getByLabel("Password", { exact: true }).fill("not-the-password")
    await page.getByRole("button", { name: "Sign in" }).click()
    await expect(page.getByText("Invalid email or password")).toBeVisible()

    await login(page, "/dealers")
    await expect(page.getByRole("heading", { name: "Dealers" })).toBeVisible()
    await expect(page.getByTestId("admin-email")).toHaveText("e2e-admin@example.com")

    await page.getByRole("button", { name: "Log out" }).click()
    await expect(page).toHaveURL(/\/login/)
    await page.goto("/pipeline")
    await expect(page).toHaveURL(/\/login/)
  })

  test("a forged cookie does not get past FastAPI", async ({ page, context }) => {
    await context.addCookies([{ name: "ab_admin_session", value: "forged", url: "http://localhost:3100" }])
    await page.goto("/pipeline")
    // proxy.ts lets the cookie through (presence only); the API rejects it -> back to login
    await expect(page).toHaveURL(/\/login\?next=/)
  })
})

test.describe("public intake form", () => {
  test("validates in the browser before sending", async ({ page }) => {
    await page.goto("/request-a-quote")
    await page.getByRole("button", { name: "Request quotes" }).click()
    await expect(page.getByText("Please enter your full name")).toBeVisible()
    await expect(page.getByText("Please choose new, used or either")).toBeVisible()
    await expect(page).toHaveURL(/\/request-a-quote$/)
  })

  test("a submitted request shows up in the CRM with its timeline", async ({ page }) => {
    const ref = await submitIntake(page, { name: "Erin Example", email: "erin@example.com", make: "Mazda", model: "CX-30" })

    await login(page, "/requests")
    await page.getByLabel("Search requests").fill("CX-30")
    await page.getByRole("link", { name: "Mazda CX-30 2024" }).click()
    await expect(page).toHaveURL(new RegExp(`/requests/${ref}`))
    await expect(page.getByRole("heading", { name: "Mazda CX-30 2024" })).toBeVisible()
    await expect(page.getByRole("link", { name: "Erin Example" })).toBeVisible()
    // No OpenAI key in E2E: outreach drafting fails and the request is closed as Failed --- visibly, not silently.
    await expect(page.getByText("Request created", { exact: true })).toBeVisible()
    await expect(page.getByText("Outreach draft failed", { exact: true })).toBeVisible()
    await expect(page.getByText("Failed", { exact: true }).first()).toBeVisible()
  })
})

test.describe("pipeline board", () => {
  test("shows every stage column and opens a card", async ({ page }) => {
    await submitIntake(page, { name: "Finn Sample", email: "finn@example.com", make: "Skoda", model: "Octavia" })
    await login(page)
    for (const key of ["new", "collecting", "evaluating", "needs_review", "winner_selected", "done", "closed"]) {
      await expect(page.getByTestId(`column-${key}`)).toBeVisible()
    }
    const card = page.getByTestId("pipeline-card").filter({ hasText: "Skoda Octavia 2024" })
    await expect(card).toBeVisible()
    await card.click()
    await expect(page.getByRole("heading", { name: "Skoda Octavia 2024" })).toBeVisible()
  })
})

test.describe("request detail", () => {
  test("add a note, then cancel the request (admin created)", async ({ page }) => {
    await login(page, "/requests/new")
    await page.getByLabel(/Full name/).fill("Gail Example")
    await page.getByLabel(/^Email/).fill("gail@example.com")
    await page.getByLabel(/^Make/).fill("Volvo")
    await page.getByLabel(/^Model/).fill("XC40")
    await page.getByLabel(/^Year/).fill("2025")
    await page.getByText("Either", { exact: true }).click()
    await page.getByLabel(/customer agreed/).click()
    await page.getByRole("button", { name: "Create request" }).click()
    await expect(page.getByRole("heading", { name: "Volvo XC40 2025" })).toBeVisible()
    await expect(page.getByText("entered by admin", { exact: false })).toBeVisible()

    await page.getByLabel("Add a note").fill("Customer prefers a call after 5pm")
    await page.getByRole("button", { name: "Add note" }).click()
    await expect(page.getByText("Customer prefers a call after 5pm")).toBeVisible()

    // Outreach already failed (no OpenAI key), so the request is FAILED and cancellable.
    await page.getByRole("button", { name: "Cancel request" }).click()
    await page.getByLabel("Reason (optional)").fill("Duplicate of another request")
    await page.getByRole("dialog").getByRole("button", { name: "Cancel request" }).click()
    await expect(page.getByText("Cancelled", { exact: true }).first()).toBeVisible()
    await expect(page.getByRole("button", { name: "Cancel request" })).toHaveCount(0)
  })

  test("dealer management: add, deactivate, reactivate", async ({ page }) => {
    await login(page, "/dealers/new")
    await page.getByLabel(/Dealer name/).fill("E2E Motors")
    await page.getByLabel(/Sales email/).fill("quotes@e2e-motors.example.com")
    await page.getByLabel("Brands sold").fill("Toyota, toyota, Kia")
    await page.getByRole("button", { name: "Add dealer" }).click()
    await expect(page.getByRole("heading", { name: "E2E Motors" })).toBeVisible()
    await expect(page.getByLabel("Brands sold")).toHaveValue("Kia, Toyota")
    await page.getByRole("button", { name: "Deactivate" }).click()
    await expect(page.getByText("Inactive", { exact: true })).toBeVisible()
    await page.getByRole("button", { name: "Reactivate" }).click()
    await expect(page.getByText("Active", { exact: true })).toBeVisible()
    await expect(page.getByText("Dealer reactivated")).toBeVisible()
  })
})
