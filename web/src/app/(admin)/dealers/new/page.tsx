import type { Metadata } from "next"
import { NewDealer } from "./new-dealer"

export const metadata: Metadata = { title: "New dealer" }

export default function NewDealerPage() {
  return <NewDealer />
}
