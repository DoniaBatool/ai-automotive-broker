import type { Metadata } from "next"
import { DealersTable } from "./dealers-table"

export const metadata: Metadata = { title: "Dealers" }

export default function DealersPage() {
  return <DealersTable />
}
