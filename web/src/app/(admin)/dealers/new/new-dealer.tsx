"use client"

import { useRouter } from "next/navigation"
import { toast } from "sonner"
import { DealerForm } from "@/components/forms/dealer-form"
import { PageHeader } from "@/components/crm/states"

export function NewDealer() {
  const router = useRouter()
  return (
    <div className="rise-in mx-auto max-w-2xl">
      <PageHeader title="New dealer" description="New dealers are active straight away and get the next request." />
      <div className="rounded-xl border bg-card p-5 sm:p-8">
        <DealerForm submitLabel="Add dealer" onSaved={(d) => { toast.success(`${d.name} added`); router.push(`/dealers/${d.id}`) }} />
      </div>
    </div>
  )
}
