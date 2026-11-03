import { describe, expect, it } from "vitest"
import type { Quote } from "@/lib/types"
import { sortQuotes } from "./request-detail"

const q = (id: number, status: Quote["status"], price: number | null, normalized: number | null = null) =>
  ({ id, status, price, normalized_price: normalized }) as Quote

describe("sortQuotes", () => {
  it("puts the winner first, then comparable quotes by compared price, then the rest", () => {
    const sorted = sortQuotes([
      q(1, "INVALID", 100),
      q(2, "NOT_WINNER", 22000, 30000),
      q(3, "WINNER", 21000, 25000),
      q(4, "NOT_WINNER", 20000, 26000),
      q(5, "NEEDS_REVIEW", null),
      q(6, "EXTRACTED", 19000),
    ])
    expect(sorted.map((x) => x.id)).toEqual([3, 4, 2, 6, 1, 5])
  })
  it("does not mutate the input", () => {
    const input = [q(2, "VALIDATED", 2), q(1, "VALIDATED", 1)]
    sortQuotes(input)
    expect(input.map((x) => x.id)).toEqual([2, 1])
  })
})
