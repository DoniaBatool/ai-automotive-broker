import type { Metadata } from "next"
import { Suspense } from "react"
import { LoadingBlock } from "@/components/crm/states"
import { RequestDetailView } from "./request-detail"

export const metadata: Metadata = { title: "Request" }

export default function RequestPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={8} />}>
      <RequestDetailView />
    </Suspense>
  )
}
