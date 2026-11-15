import type { Metadata } from "next"
import { Suspense } from "react"
import { LoginForm } from "./login-form"

export const metadata: Metadata = { title: "Login" }

export default function LoginPage() {
  return (
    <main className="sidebar-surface relative flex min-h-dvh items-center justify-center overflow-hidden p-4">
      <div className="pointer-events-none absolute -right-24 -bottom-24 size-96 rounded-full bg-sky-500/20 blur-3xl" aria-hidden />
      <Suspense>
        <LoginForm />
      </Suspense>
    </main>
  )
}
