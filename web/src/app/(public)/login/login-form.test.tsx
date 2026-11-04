import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

const replace = vi.fn()
let search = new URLSearchParams()
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  useSearchParams: () => search,
}))

import { LoginForm, safeNext } from "./login-form"

describe("safeNext", () => {
  it.each([
    [null, "/pipeline"],
    ["/requests/REQ-1", "/requests/REQ-1"],
    ["https://evil.example.com", "/pipeline"],
    ["//evil.example.com", "/pipeline"],
    ["/\\evil.example.com", "/pipeline"],
    ["/login?next=/x", "/pipeline"],
  ])("%s -> %s", (input, expected) => {
    expect(safeNext(input)).toBe(expected)
  })
})

describe("LoginForm", () => {
  beforeEach(() => {
    replace.mockReset()
    search = new URLSearchParams()
  })

  it("logs in and goes to the requested page", async () => {
    search = new URLSearchParams("next=/review")
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "1", email: "a@example.com", full_name: "" })))
    vi.stubGlobal("fetch", fetch)
    const user = userEvent.setup()
    render(<LoginForm />)
    await user.type(screen.getByLabelText("Email"), "a@example.com")
    await user.type(screen.getByLabelText("Password"), "secret-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/review"))
    expect(fetch.mock.calls[0][0]).toBe("/api/auth/login")
  })

  it("shows the server error and stays on the page", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Invalid email or password" }), { status: 401 })))
    const user = userEvent.setup()
    render(<LoginForm />)
    await user.type(screen.getByLabelText("Email"), "a@example.com")
    await user.type(screen.getByLabelText("Password"), "wrong")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password")
    expect(replace).not.toHaveBeenCalled()
  })

  it("toggles password visibility with the eye button", async () => {
    const user = userEvent.setup()
    render(<LoginForm />)
    const input = screen.getByLabelText("Password") as HTMLInputElement
    expect(input.type).toBe("password")
    await user.click(screen.getByRole("button", { name: "Show password" }))
    expect(input.type).toBe("text")
    await user.click(screen.getByRole("button", { name: "Hide password" }))
    expect(input.type).toBe("password")
  })

  it("keeps the button disabled until both fields are filled", () => {
    render(<LoginForm />)
    expect(screen.getByRole("button", { name: "Sign in" })).toBeDisabled()
  })
})
