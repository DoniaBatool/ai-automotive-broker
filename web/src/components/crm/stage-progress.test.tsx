import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { progressFor, StageProgress } from "./stage-progress"

describe("StageProgress", () => {
  it("maps stages to the current step", () => {
    expect(progressFor("NEW")).toEqual({ current: 0, stopped: false })
    expect(progressFor("COLLECTING")).toEqual({ current: 2, stopped: false })
    expect(progressFor("NEEDS_REVIEW")).toEqual({ current: 3, stopped: false })
    expect(progressFor("NOTIFIED")).toEqual({ current: 5, stopped: false })
    expect(progressFor("CANCELLED").stopped).toBe(true)
  })

  it("marks earlier steps done and the current step as current", () => {
    render(<StageProgress stage="COLLECTING" />)
    const steps = screen.getAllByRole("listitem")
    expect(steps).toHaveLength(5)
    expect(steps[0]).toHaveTextContent("Request (done)")
    expect(steps[2]).toHaveAttribute("aria-current", "step")
    expect(steps[4]).not.toHaveAttribute("aria-current")
  })

  it("shows every step as done once the winner is notified, and none for a stopped request", () => {
    const { unmount } = render(<StageProgress stage="NOTIFIED" />)
    expect(screen.getAllByText("(done)", { exact: false })).toHaveLength(5)
    unmount()
    render(<StageProgress stage="FAILED" />)
    expect(screen.queryByText("(done)", { exact: false })).toBeNull()
    expect(screen.getAllByRole("listitem").some((li) => li.hasAttribute("aria-current"))).toBe(false)
  })
})
