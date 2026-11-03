import type { Metadata } from "next"
import { Suspense } from "react"
import { LoadingBlock } from "@/components/crm/states"
import { RequestsTable } from "./requests-table"

export const metadata: Metadata = { title: "Requests" }

export default function RequestsPage() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <RequestsTable />
    </Suspense>
  )
}
