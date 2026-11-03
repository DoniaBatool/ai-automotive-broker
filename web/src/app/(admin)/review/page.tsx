import type { Metadata } from "next"
import { ReviewQueueView } from "./review-queue"

export const metadata: Metadata = { title: "Review queue" }

export default function ReviewPage() {
  return <ReviewQueueView />
}
