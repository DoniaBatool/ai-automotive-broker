import { describe, expect, it } from "vitest"
import { eventLabel, formatCountdown, formatDate, formatMoney, STAGE_LABEL, STAGE_TONE } from "./format"

describe("formatMoney", () => {
  it("formats known currencies", () => {
    expect(formatMoney(21500, "GBP")).toBe("£21,500.00")
    expect(formatMoney(21500.5, "USD")).toContain("21,500.50")
  })
  it("handles missing values", () => {
    expect(formatMoney(null, "USD")).toBe("—")
    expect(formatMoney(undefined)).toBe("—")
    expect(formatMoney(Number.NaN, "USD")).toBe("—")
  })
  it("falls back for unknown or missing currency", () => {
    expect(formatMoney(1000)).toBe("1,000")
    expect(formatMoney(1000, "usd")).toBe("1,000 usd")
  })
})

describe("formatCountdown", () => {
  const now = new Date("2026-10-27T12:00:00Z")
  it("shows time left before the deadline", () => {
    expect(formatCountdown("2026-10-28T11:30:00Z", now)).toBe("closes in 23h 30m")
    expect(formatCountdown("2026-10-27T12:05:00Z", now)).toBe("closes in 5m")
  })
  it("shows how long ago it closed", () => {
    expect(formatCountdown("2026-10-27T10:00:00Z", now)).toBe("closed 2h 0m ago")
  })
  it("handles no deadline", () => {
    expect(formatCountdown(null, now)).toBe("—")
  })
})

describe("labels", () => {
  it("every stage has a label and a tone", () => {
    for (const stage of Object.keys(STAGE_LABEL)) {
      expect(STAGE_TONE[stage as keyof typeof STAGE_TONE]).toBeTruthy()
    }
    expect(Object.keys(STAGE_LABEL)).toHaveLength(11)
  })
  it("turns event types into sentences", () => {
    expect(eventLabel("QUOTE_NEEDS_REVIEW")).toBe("Quote needs review")
    expect(eventLabel("")).toBe("")
  })
  it("formats plain dates without timezone shifts", () => {
    expect(formatDate("2026-11-02")).toBe("2 Nov 2026")
    expect(formatDate("not a date")).toBe("—")
  })
})
