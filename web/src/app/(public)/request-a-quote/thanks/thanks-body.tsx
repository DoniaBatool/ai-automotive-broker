"use client"

import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { CheckCircle2 } from "lucide-react"

export function ThanksBody() {
  const ref = useSearchParams().get("ref")
  return (
    <>
      <CheckCircle2 className="mx-auto mb-3 size-10 text-success" aria-hidden />
      <h1 className="text-2xl font-semibold tracking-tight">Thank you — request received</h1>
      <p className="mt-2 text-muted-foreground">
        We are asking our dealers for their best offer. We will be in touch by email.
      </p>
      {ref ? (
        <p className="mt-4 text-sm">
          Your reference: <span className="font-mono font-semibold" data-testid="reference">{ref}</span>
        </p>
      ) : null}
      <Link href="/request-a-quote" className="mt-6 inline-block text-sm text-primary underline-offset-4 hover:underline">
        Submit another request
      </Link>
    </>
  )
}
