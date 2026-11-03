"use client"

import { useRouter } from "next/navigation"
import { IntakeForm } from "@/components/forms/intake-form"

export function PublicIntake() {
  const router = useRouter()
  return (
    <IntakeForm
      mode="public"
      onSubmitted={(ref) => router.push(`/request-a-quote/thanks?ref=${encodeURIComponent(ref)}`)}
    />
  )
}
