import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import { IntakeForm } from "./intake-form"

function mockFetch(handler: (url: string, init?: RequestInit) => Response) {
  const fn = vi.fn((url: string, init?: RequestInit) => Promise.resolve(handler(url, init)))
  vi.stubGlobal("fetch", fn)
  return fn
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

async function fillValid(user: ReturnType<typeof userEvent.setup>, consent: RegExp = /I agree/) {
  await user.type(screen.getByLabelText(/Full name/), "Jane Example")
  await user.type(screen.getByLabelText(/^Email/), "jane@example.com")
  await user.type(screen.getByLabelText(/^Make/), "Honda")
  await user.type(screen.getByLabelText(/^Model/), "Civic")
  await user.type(screen.getByLabelText(/^Year/), "2024")
  await user.click(screen.getByLabelText("Used"))
  await user.click(screen.getByLabelText(consent))
}

describe("IntakeForm (public)", () => {
  it("shows field errors and does not submit an empty form", async () => {
    const fetch = mockFetch(() => json({ token: "t" }))
    const onSubmitted = vi.fn()
    const user = userEvent.setup()
    render(<IntakeForm mode="public" onSubmitted={onSubmitted} />)
    await user.click(screen.getByRole("button", { name: "Request quotes" }))
    expect(await screen.findByText("Please enter your full name")).toBeInTheDocument()
    expect(screen.getByText("Please agree so we can contact you about this request")).toBeInTheDocument()
    expect(screen.getByLabelText(/Full name/)).toHaveAttribute("aria-invalid", "true")
    expect(onSubmitted).not.toHaveBeenCalled()
    expect(fetch.mock.calls.filter(([u]) => String(u).includes("quote-requests"))).toHaveLength(0)
  })

  it("sends the payload with the form token and honeypot, then reports the reference", async () => {
    const fetch = mockFetch((url) =>
      url.endsWith("/form-token") ? json({ token: "123.abc" }) : json({ reference: "REQ-ABC123" }, 202),
    )
    const onSubmitted = vi.fn()
    const user = userEvent.setup()
    render(<IntakeForm mode="public" onSubmitted={onSubmitted} />)
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/public/form-token", expect.anything()))
    await fillValid(user)
    await user.click(screen.getByRole("button", { name: "Request quotes" }))
    await waitFor(() => expect(onSubmitted).toHaveBeenCalledWith("REQ-ABC123"))
    const [, init] = fetch.mock.calls.find(([u]) => String(u).endsWith("/quote-requests"))!
    const body = JSON.parse(String(init!.body))
    expect(body).toMatchObject({
      full_name: "Jane Example", vehicle_year: 2024, vehicle_condition: "used", consent: true,
      form_token: "123.abc", company_website: "", budget: null,
    })
  })

  it("asks for the currency once a budget is entered", async () => {
    mockFetch(() => json({ token: "t" }))
    const user = userEvent.setup()
    render(<IntakeForm mode="public" onSubmitted={vi.fn()} />)
    await fillValid(user)
    await user.type(screen.getByLabelText(/^Budget/), "25000")
    await user.click(screen.getByRole("button", { name: "Request quotes" }))
    expect(await screen.findByText("Please choose the currency")).toBeInTheDocument()
  })

  it("shows server-side validation errors next to the field", async () => {
    mockFetch((url) =>
      url.endsWith("/form-token")
        ? json({ token: "t" })
        : json({ detail: [{ loc: ["body", "email"], msg: "value is not a valid email address" }] }, 422),
    )
    const user = userEvent.setup()
    render(<IntakeForm mode="public" onSubmitted={vi.fn()} />)
    await fillValid(user)
    await user.click(screen.getByRole("button", { name: "Request quotes" }))
    expect(await screen.findAllByText("value is not a valid email address")).not.toHaveLength(0)
    expect(screen.getByRole("button", { name: "Request quotes" })).toBeEnabled()
  })
})

describe("IntakeForm (admin)", () => {
  it("posts to the admin endpoint without spam fields", async () => {
    const fetch = mockFetch(() => json({ reference: "REQ-ADMIN1" }, 201))
    const onSubmitted = vi.fn()
    const user = userEvent.setup()
    render(<IntakeForm mode="admin" onSubmitted={onSubmitted} />)
    expect(screen.queryByLabelText("Company website")).not.toBeInTheDocument()
    expect(screen.getByText(/The customer agreed/)).toBeInTheDocument()
    await fillValid(user, /customer agreed/)
    await user.click(screen.getByRole("button", { name: "Create request" }))
    await waitFor(() => expect(onSubmitted).toHaveBeenCalledWith("REQ-ADMIN1"))
    const [url, init] = fetch.mock.calls[0]
    expect(url).toBe("/api/admin/requests")
    expect(JSON.parse(String(init!.body))).not.toHaveProperty("form_token")
  })
})
