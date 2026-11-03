import { describe, expect, it, vi } from "vitest"
import { api, ApiError, parseApiError, qs } from "./api"

describe("parseApiError", () => {
  it("uses a string detail as the message", () => {
    const e = parseApiError(409, { detail: "A dealer with this sales email already exists" })
    expect(e.message).toBe("A dealer with this sales email already exists")
    expect(e.status).toBe(409)
  })
  it("maps FastAPI 422 issues to fields", () => {
    const e = parseApiError(422, {
      detail: [
        { loc: ["body", "email"], msg: "value is not a valid email address" },
        { loc: ["body"], msg: "Value error, Choose the budget currency" },
      ],
    })
    expect(e.fieldErrors).toEqual({ email: "value is not a valid email address", _form: "Choose the budget currency" })
    expect(e.message).toBe("value is not a valid email address")
  })
  it("has friendly fallbacks", () => {
    expect(parseApiError(429, null).message).toMatch(/Too many attempts/)
    expect(parseApiError(500, null).message).toBe("Request failed (500)")
  })
})

describe("qs", () => {
  it("drops empty values", () => {
    expect(qs({ q: "civic", stage: "", page: 2, x: null, y: undefined })).toBe("?q=civic&page=2")
    expect(qs({})).toBe("")
  })
})

describe("api", () => {
  it("sends JSON to /api with same-origin credentials", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }))
    vi.stubGlobal("fetch", fetchMock)
    await expect(api("/admin/dealers", { method: "POST", body: { name: "X" } })).resolves.toEqual({ ok: 1 })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe("/api/admin/dealers")
    expect(init).toMatchObject({ method: "POST", credentials: "same-origin", body: '{"name":"X"}' })
  })
  it("throws ApiError with the server message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Nope" }), { status: 409 })))
    await expect(api("/x")).rejects.toMatchObject({ status: 409, message: "Nope" })
  })
  it("returns undefined for 204", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(api("/auth/logout", { method: "POST" })).resolves.toBeUndefined()
  })
  it("sends the user to /login on 401 and keeps where they were", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 401 })))
    const assign = vi.fn()
    vi.stubGlobal("location", { ...window.location, pathname: "/requests/REQ-1", search: "?a=b", assign })
    await expect(api("/admin/stats")).rejects.toBeInstanceOf(ApiError)
    expect(assign).toHaveBeenCalledWith("/login?next=%2Frequests%2FREQ-1%3Fa%3Db")
  })
  it("does not redirect when asked not to", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Invalid email or password" }), { status: 401 })))
    await expect(api("/auth/login", { method: "POST", body: {}, redirectOn401: false })).rejects.toMatchObject({
      message: "Invalid email or password",
    })
  })
})
