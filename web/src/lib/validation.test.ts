import { describe, expect, it } from "vitest"
import { EMPTY_INTAKE, toIntakePayload, validateIntake, type IntakeFormValues } from "./validation"

const today = new Date("2026-10-27T10:00:00")
const valid: IntakeFormValues = {
  ...EMPTY_INTAKE,
  full_name: "Jane Example",
  email: "jane@example.com",
  vehicle_make: "Honda",
  vehicle_model: "Civic",
  vehicle_year: "2024",
  vehicle_condition: "used",
  consent: true,
}

describe("validateIntake", () => {
  it("accepts a complete minimal form", () => {
    expect(validateIntake(valid, today)).toEqual({})
  })
  it("flags every required field on an empty form", () => {
    const e = validateIntake(EMPTY_INTAKE, today)
    expect(Object.keys(e).sort()).toEqual(
      ["consent", "email", "full_name", "vehicle_condition", "vehicle_make", "vehicle_model", "vehicle_year"].sort(),
    )
  })
  it.each([
    [{ vehicle_year: "1899" }, "vehicle_year"],
    [{ vehicle_year: "2028" }, "vehicle_year"],
    [{ vehicle_year: "20x4" }, "vehicle_year"],
    [{ email: "jane@" }, "email"],
    [{ phone: "call me" }, "phone"],
    [{ needed_by: "2026-10-26" }, "needed_by"],
    [{ budget: "20000" }, "budget_currency"],
    [{ budget: "-1", budget_currency: "USD" }, "budget"],
    [{ budget: "20000", budget_currency: "JPY" }, "budget_currency"],
    [{ required_features: "x".repeat(2001) }, "required_features"],
    [{ consent: false }, "consent"],
  ])("rejects %o", (override, field) => {
    expect(validateIntake({ ...valid, ...override } as IntakeFormValues, today)).toHaveProperty(field)
  })
  it("accepts next year, today's date and a budget with currency", () => {
    expect(validateIntake({ ...valid, vehicle_year: "2027", needed_by: "2026-10-27", budget: "1", budget_currency: "GBP" }, today)).toEqual({})
  })
})

describe("toIntakePayload", () => {
  it("trims, converts numbers and nulls empty optionals", () => {
    const p = toIntakePayload({ ...valid, full_name: "  Jane  ", trim: " ", budget: "", budget_currency: "USD" })
    expect(p).toMatchObject({ full_name: "Jane", vehicle_year: 2024, trim: null, budget: null, budget_currency: null, phone: null })
  })
  it("keeps the currency only with a budget", () => {
    expect(toIntakePayload({ ...valid, budget: "25000", budget_currency: "EUR" })).toMatchObject({ budget: 25000, budget_currency: "EUR" })
  })
})
