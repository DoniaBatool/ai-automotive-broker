import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { QuoteStatusBadge, StageBadge } from "./badges"
import { Timeline } from "./timeline"
import type { TimelineEvent } from "@/lib/types"

describe("badges", () => {
  it("shows human labels", () => {
    render(<><StageBadge stage="NEEDS_REVIEW" /><QuoteStatusBadge status="WINNER" /></>)
    expect(screen.getByText("Needs review")).toHaveClass("bg-amber-50")
    expect(screen.getByText("Winner")).toHaveClass("bg-emerald-50")
  })
})

describe("Timeline", () => {
  const event = (id: number, type: string, actor: TimelineEvent["actor_type"], summary: string): TimelineEvent => ({
    id, occurred_at: "2026-10-27T10:00:00Z", event_type: type, actor_type: actor, actor_admin_id: null,
    summary, request_id: "REQ-1", contact_id: null, dealer_id: null, quote_id: null, data: null,
  })
  it("lists events with actor and summary", () => {
    render(<Timeline events={[event(2, "WINNER_SELECTED", "system", "Winner: XYZ Cars"), event(1, "QUOTE_EXTRACTED", "ai", "Quote extracted")]} />)
    const items = screen.getAllByRole("listitem")
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent("Winner selected")
    expect(items[0]).toHaveTextContent("Winner: XYZ Cars")
    expect(items[1]).toHaveTextContent("AI")
  })
  it("has an empty state", () => {
    render(<Timeline events={[]} />)
    expect(screen.getByText("No activity yet.")).toBeInTheDocument()
  })
})
