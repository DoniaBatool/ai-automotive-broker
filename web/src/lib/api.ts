// Browser-side API client. Every call goes to /api/* on THIS origin; the
// Next.js rewrite forwards it to FastAPI, so the httpOnly admin cookie is
// sent automatically. web/ never talks to the database, OpenAI or SendGrid.

export class ApiError extends Error {
  status: number
  fieldErrors: Record<string, string>

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

interface ValidationIssue {
  loc?: (string | number)[]
  msg?: string
}

/** Turn a FastAPI error body into a message + per-field errors. */
export function parseApiError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === "string") return new ApiError(status, detail)
  if (Array.isArray(detail)) {
    const fieldErrors: Record<string, string> = {}
    for (const issue of detail as ValidationIssue[]) {
      const loc = (issue.loc ?? []).filter((p) => p !== "body")
      const field = loc.length ? String(loc[loc.length - 1]) : "_form"
      const msg = (issue.msg ?? "Invalid value").replace(/^Value error, /, "")
      if (!fieldErrors[field]) fieldErrors[field] = msg
    }
    const first = Object.values(fieldErrors)[0] ?? "Please check the form"
    return new ApiError(status, first, fieldErrors)
  }
  if (status === 429) return new ApiError(status, "Too many attempts. Please wait a minute and try again.")
  return new ApiError(status, `Request failed (${status})`)
}

type Options = { method?: string; body?: unknown; signal?: AbortSignal; redirectOn401?: boolean }

export async function api<T>(path: string, { method = "GET", body, signal, redirectOn401 = true }: Options = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    signal,
    credentials: "same-origin",
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    cache: "no-store",
  })
  if (res.status === 401 && redirectOn401 && typeof window !== "undefined") {
    const next = encodeURIComponent(window.location.pathname + window.location.search)
    // Full page load on purpose: drops all in-memory admin data.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign(`/login?next=${next}`)
    throw new ApiError(401, "Not logged in")
  }
  if (res.status === 204) return undefined as T
  let data: unknown = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) throw parseApiError(res.status, data)
  return data as T
}

export function qs(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== "") search.set(k, String(v))
  }
  const s = search.toString()
  return s ? `?${s}` : ""
}
