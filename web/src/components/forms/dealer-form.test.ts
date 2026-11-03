import { describe, expect, it } from "vitest"
import { dealerToForm, parseMakes, validateDealer } from "./dealer-form"

describe("dealer form helpers", () => {
  it("parses brands, de-duplicating case-insensitively", () => {
    expect(parseMakes("Toyota, honda , TOYOTA,, Kia")).toEqual(["Toyota", "honda", "Kia"])
    expect(parseMakes("")).toEqual([])
  })
  it("requires a name and a valid sales email", () => {
    expect(validateDealer({ ...dealerToForm(), name: "", sales_email: "x" })).toEqual({
      name: "Dealer name is required",
      sales_email: "Enter the dealer's sales email",
    })
    expect(validateDealer({ ...dealerToForm(), name: "Example Motors", sales_email: "q@example.com" })).toEqual({})
  })
  it("fills the form from a dealer", () => {
    expect(dealerToForm(null).makes).toBe("")
    expect(
      dealerToForm({
        id: "1", name: "Example Motors", sales_email: "q@example.com", contact_name: null, phone: null, address: null,
        status: "active", makes: ["Toyota", "Kia"], notes: null, created_at: "", updated_at: "",
      }).makes,
    ).toBe("Toyota, Kia")
  })
})
