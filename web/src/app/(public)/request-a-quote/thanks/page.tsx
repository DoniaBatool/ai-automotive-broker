import type { Metadata } from "next"
import { Suspense } from "react"
import { ThanksBody } from "./thanks-body"

export const metadata: Metadata = { title: "Request received" }

export default function ThanksPage() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-background p-4">
      <div className="rise-in w-full max-w-lg rounded-xl border bg-card p-8 text-center shadow-sm">
        <Suspense>
          <ThanksBody />
        </Suspense>
      </div>
    </main>
  )
}
