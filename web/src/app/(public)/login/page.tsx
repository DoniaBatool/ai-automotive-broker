import type { Metadata } from "next"
import { Suspense } from "react"
import { LoginForm } from "./login-form"

export const metadata: Metadata = { title: "Login" }

export default function LoginPage() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-sidebar p-4">
      <Suspense>
        <LoginForm />
      </Suspense>
    </main>
  )
}
