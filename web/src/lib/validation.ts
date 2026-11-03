// Client-side validation for the intake form. Mirrors IntakeRequestIn in
// app/schemas/crm.py --- the backend check is the real one; this only gives
// instant feedback.

export const SUPPORTED_CURRENCIES = ["USD", "EUR", "GBP"] as const
export const PHONE_RE = /^[0-9 +\-()]{6,30}$/
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export interface IntakeFormValues {
  full_name: string
  email: string
  phone: string
  vehicle_make: string
  vehicle_model: string
  vehicle_year: string
  trim: string
  vehicle_condition: string
  preferred_colour: string
  needed_by: string
  required_features: string
  budget: string
  budget_currency: string
  other_requirements: string
  consent: boolean
}

export const EMPTY_INTAKE: IntakeFormValues = {
  full_name: "",
  email: "",
  phone: "",
  vehicle_make: "",
  vehicle_model: "",
  vehicle_year: "",
  trim: "",
  vehicle_condition: "",
  preferred_colour: "",
  needed_by: "",
  required_features: "",
  budget: "",
  budget_currency: "",
  other_requirements: "",
  consent: false,
}

function todayIso(today: Date): string {
  const y = today.getFullYear()
  const m = String(today.getMonth() + 1).padStart(2, "0")
  const d = String(today.getDate()).padStart(2, "0")
  return `${y}-${m}-${d}`
}

export function validateIntake(v: IntakeFormValues, today: Date = new Date()): Record<string, string> {
  const e: Record<string, string> = {}
  const name = v.full_name.trim()
  if (name.length < 2) e.full_name = "Please enter your full name"
  else if (name.length > 200) e.full_name = "Name is too long"
  if (!EMAIL_RE.test(v.email.trim())) e.email = "Please enter a valid email address"
  if (v.phone.trim() && !PHONE_RE.test(v.phone.trim()))
    e.phone = "Phone may only contain digits, spaces, +, -, ( and )"
  if (!v.vehicle_make.trim()) e.vehicle_make = "Please enter the make (e.g. Toyota)"
  if (!v.vehicle_model.trim()) e.vehicle_model = "Please enter the model (e.g. Corolla)"
  const maxYear = today.getFullYear() + 1
  const year = Number(v.vehicle_year)
  if (!v.vehicle_year.trim() || !Number.isInteger(year) || year < 1900 || year > maxYear)
    e.vehicle_year = `Year must be between 1900 and ${maxYear}`
  if (!["new", "used", "either"].includes(v.vehicle_condition)) e.vehicle_condition = "Please choose new, used or either"
  if (v.needed_by && v.needed_by < todayIso(today)) e.needed_by = "Please choose today or a later date"
  if (v.required_features.length > 2000) e.required_features = "Please keep this under 2000 characters"
  if (v.other_requirements.length > 2000) e.other_requirements = "Please keep this under 2000 characters"
  if (v.budget.trim()) {
    const budget = Number(v.budget)
    if (!Number.isFinite(budget) || budget <= 0 || budget > 10_000_000) e.budget = "Please enter a budget above 0"
    if (!SUPPORTED_CURRENCIES.includes(v.budget_currency as (typeof SUPPORTED_CURRENCIES)[number]))
      e.budget_currency = "Please choose the currency"
  }
  if (!v.consent) e.consent = "Please agree so we can contact you about this request"
  return e
}

const opt = (s: string) => (s.trim() ? s.trim() : null)

export function toIntakePayload(v: IntakeFormValues) {
  return {
    full_name: v.full_name.trim(),
    email: v.email.trim(),
    phone: opt(v.phone),
    vehicle_make: v.vehicle_make.trim(),
    vehicle_model: v.vehicle_model.trim(),
    vehicle_year: Number(v.vehicle_year),
    trim: opt(v.trim),
    vehicle_condition: v.vehicle_condition as "new" | "used" | "either",
    preferred_colour: opt(v.preferred_colour),
    needed_by: v.needed_by || null,
    required_features: opt(v.required_features),
    budget: v.budget.trim() ? Number(v.budget) : null,
    budget_currency: v.budget.trim() ? v.budget_currency : null,
    other_requirements: opt(v.other_requirements),
    consent: v.consent,
  }
}
