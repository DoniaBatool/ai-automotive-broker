import type { Metadata } from "next"
import { Suspense } from "react"
import { LoadingBlock } from "@/components/crm/states"
import { DealerDetailView } from "./dealer-detail"

export const metadata: Metadata = { title: "Dealer" }

export default function DealerPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={6} />}>
      <DealerDetailView />
    </Suspense>
  )
}
