"use client"

import { useRouter } from "next/navigation"
import { toast } from "sonner"
import { IntakeForm } from "@/components/forms/intake-form"
import { PageHeader } from "@/components/crm/states"

export function NewRequest() {
  const router = useRouter()
  return (
    <div className="rise-in mx-auto max-w-3xl">
      <PageHeader title="New request" description="For a customer who called or walked in. It goes through the same pipeline as the public form." />
      <div className="rounded-xl border bg-card p-5 sm:p-8">
        <IntakeForm
          mode="admin"
          onSubmitted={(ref) => {
            toast.success("Request created — outreach is on its way")
            router.push(`/requests/${ref}`)
          }}
        />
      </div>
    </div>
  )
}
