import { NextResponse } from "next/server"
import type { NextRequest } from "next/server"

// Optimistic check ONLY (CRM_SPEC.md §7.1): if the admin cookie is missing,
// send the visitor to /login. Whether the session is actually valid is
// decided by FastAPI on every /api/admin call --- never here.
const COOKIE_NAME = process.env.SESSION_COOKIE_NAME ?? "ab_admin_session"

export function proxy(request: NextRequest) {
  if (request.cookies.has(COOKIE_NAME)) return NextResponse.next()
  const url = new URL("/login", request.url)
  const next = request.nextUrl.pathname + request.nextUrl.search
  if (next !== "/") url.searchParams.set("next", next)
  return NextResponse.redirect(url)
}

export const config = {
  matcher: [
    "/",
    "/pipeline/:path*",
    "/requests/:path*",
    "/review/:path*",
    "/contacts/:path*",
    "/dealers/:path*",
  ],
}
