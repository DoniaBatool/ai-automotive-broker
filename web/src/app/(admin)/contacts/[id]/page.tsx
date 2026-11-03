import type { Metadata } from "next"
import { Suspense } from "react"
import { LoadingBlock } from "@/components/crm/states"
import { ContactDetailView } from "./contact-detail"

export const metadata: Metadata = { title: "Contact" }

export default function ContactPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={6} />}>
      <ContactDetailView />
    </Suspense>
  )
}
