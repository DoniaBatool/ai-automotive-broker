"use client"

import { useEffect, useState, useSyncExternalStore } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api, ApiError } from "@/lib/api"
import { EMPTY_INTAKE, SUPPORTED_CURRENCIES, toIntakePayload, validateIntake, type IntakeFormValues } from "@/lib/validation"
import { cn } from "@/lib/utils"

type Mode = "public" | "admin"

const noopSubscribe = () => () => {}
const clientMaxYear = () => new Date().getFullYear() + 1
const serverMaxYear = () => undefined

function Field({
  id, label, error, required, hint, children, className,
}: {
  id: string; label: string; error?: string; required?: boolean; hint?: string; children: React.ReactNode; className?: string
}) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>
        {label}
        {required ? <span className="text-destructive" aria-hidden> *</span> : <span className="font-normal text-muted-foreground"> (optional)</span>}
      </Label>
      {children}
      {hint && !error ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
      {error ? (
        <p id={`${id}-error`} className="text-xs text-destructive" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}

const selectClass =
  "h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-invalid:border-destructive"

export function IntakeForm({ mode, onSubmitted }: { mode: Mode; onSubmitted: (reference: string) => void }) {
  const [values, setValues] = useState<IntakeFormValues>(EMPTY_INTAKE)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [token, setToken] = useState<string | null>(null)
  const [honeypot, setHoneypot] = useState("")
  // The current year is read in the browser only (never during prerender).
  const maxYear = useSyncExternalStore(noopSubscribe, clientMaxYear, serverMaxYear)

  useEffect(() => {
    if (mode !== "public") return
    api<{ token: string }>("/public/form-token", { redirectOn401: false })
      .then((r) => setToken(r.token))
      .catch(() => setToken(null))
  }, [mode])

  function set<K extends keyof IntakeFormValues>(key: K, value: IntakeFormValues[K]) {
    setValues((v) => ({ ...v, [key]: value }))
    if (errors[key as string]) setErrors((e) => ({ ...e, [key as string]: "" }))
  }

  const text = (key: keyof IntakeFormValues) => ({
    id: key,
    name: key,
    value: values[key] as string,
    "aria-invalid": errors[key] ? true : undefined,
    "aria-describedby": errors[key] ? `${key}-error` : undefined,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      set(key, e.target.value as never),
  })

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    setFormError(null)
    const found = validateIntake(values)
    setErrors(found)
    if (Object.values(found).some(Boolean)) {
      document.getElementById(Object.keys(found).find((k) => found[k]) ?? "")?.focus()
      return
    }
    setBusy(true)
    try {
      const payload = toIntakePayload(values)
      const res =
        mode === "public"
          ? await api<{ reference: string }>("/public/quote-requests", {
              method: "POST",
              body: { ...payload, company_website: honeypot, form_token: token },
              redirectOn401: false,
            })
          : await api<{ reference: string }>("/admin/requests", { method: "POST", body: payload })
      onSubmitted(res.reference)
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors)
        setFormError(err.message)
      } else {
        setFormError("Could not reach the server. Please try again.")
      }
      setBusy(false)
    }
  }


  return (
    <form onSubmit={onSubmit} noValidate className="space-y-8" aria-label="Vehicle request form">
      <fieldset className="space-y-4">
        <legend className="mb-2 text-base font-semibold">{mode === "public" ? "Your details" : "Customer details"}</legend>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="full_name" label="Full name" required error={errors.full_name} className="sm:col-span-2">
            <Input autoComplete="name" {...text("full_name")} />
          </Field>
          <Field id="email" label="Email" required error={errors.email}>
            <Input type="email" autoComplete="email" {...text("email")} />
          </Field>
          <Field id="phone" label="Phone" error={errors.phone}>
            <Input type="tel" autoComplete="tel" {...text("phone")} />
          </Field>
        </div>
      </fieldset>

      <fieldset className="space-y-4">
        <legend className="mb-2 text-base font-semibold">The vehicle</legend>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="vehicle_make" label="Make" required error={errors.vehicle_make}>
            <Input placeholder="e.g. Toyota" {...text("vehicle_make")} />
          </Field>
          <Field id="vehicle_model" label="Model" required error={errors.vehicle_model}>
            <Input placeholder="e.g. Corolla" {...text("vehicle_model")} />
          </Field>
          <Field id="vehicle_year" label="Year" required error={errors.vehicle_year}>
            <Input type="number" inputMode="numeric" min={1900} max={maxYear} placeholder={maxYear ? String(maxYear - 1) : undefined} {...text("vehicle_year")} />
          </Field>
          <Field id="trim" label="Trim" error={errors.trim}>
            <Input placeholder="e.g. GLi" {...text("trim")} />
          </Field>
          <Field id="preferred_colour" label="Colour" error={errors.preferred_colour}>
            <Input placeholder="e.g. White" {...text("preferred_colour")} />
          </Field>
          <Field id="needed_by" label="Needed by" error={errors.needed_by}>
            <Input type="date" {...text("needed_by")} />
          </Field>
        </div>

        <div className="space-y-1.5">
          <span id="condition-label" className="text-sm font-medium">
            New or used<span className="text-destructive" aria-hidden> *</span>
          </span>
          <div role="radiogroup" aria-labelledby="condition-label" aria-invalid={errors.vehicle_condition ? true : undefined}
            className="grid grid-cols-3 gap-2 sm:max-w-md">
            {(["new", "used", "either"] as const).map((c) => (
              <label
                key={c}
                className={cn(
                  "flex cursor-pointer items-center justify-center rounded-md border px-3 py-2 text-sm transition-colors duration-150",
                  "has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
                  values.vehicle_condition === c ? "border-primary bg-accent font-medium text-accent-foreground" : "bg-card hover:bg-muted",
                )}
              >
                <input type="radio" name="vehicle_condition" value={c} className="sr-only"
                  checked={values.vehicle_condition === c} onChange={() => set("vehicle_condition", c)} />
                {c === "either" ? "Either" : c === "new" ? "New" : "Used"}
              </label>
            ))}
          </div>
          {errors.vehicle_condition ? <p className="text-xs text-destructive" role="alert">{errors.vehicle_condition}</p> : null}
        </div>

        <Field id="required_features" label="Must-have features" error={errors.required_features}>
          <Textarea rows={3} placeholder="e.g. automatic, sunroof, parking sensors" {...text("required_features")} />
        </Field>

        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="budget" label="Budget" error={errors.budget} className="sm:col-span-2">
            <Input type="number" inputMode="decimal" min={0} step="any" {...text("budget")} />
          </Field>
          <Field id="budget_currency" label="Currency" error={errors.budget_currency}
            required={Boolean(values.budget.trim())}>
            <select className={selectClass} {...text("budget_currency")}>
              <option value="">Choose…</option>
              {SUPPORTED_CURRENCIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </Field>
        </div>

        <Field id="other_requirements" label="Anything else?" error={errors.other_requirements}>
          <Textarea rows={3} {...text("other_requirements")} />
        </Field>
      </fieldset>

      {mode === "public" ? (
        // Honeypot: hidden from people and screen readers; bots fill it in.
        <div aria-hidden="true" className="absolute -left-[10000px] h-px w-px overflow-hidden">
          <label htmlFor="company_website">Company website</label>
          <input id="company_website" name="company_website" tabIndex={-1} autoComplete="off"
            value={honeypot} onChange={(e) => setHoneypot(e.target.value)} />
        </div>
      ) : null}

      <div className="space-y-1.5">
        <div className="flex items-start gap-3">
          <Checkbox id="consent" checked={values.consent} aria-invalid={errors.consent ? true : undefined}
            onCheckedChange={(v) => set("consent", v === true)} className="mt-0.5" />
          <Label htmlFor="consent" className="leading-snug font-normal">
            {mode === "public"
              ? "I agree that you may contact me about this vehicle request."
              : "The customer agreed to be contacted about this request."}
          </Label>
        </div>
        {errors.consent ? <p className="text-xs text-destructive" role="alert">{errors.consent}</p> : null}
      </div>

      {formError ? (
        <p role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-900">
          {formError}
        </p>
      ) : null}

      <Button type="submit" size="lg" disabled={busy} className="w-full sm:w-auto">
        {busy ? <Loader2 className="animate-spin" aria-hidden /> : null}
        {busy ? "Sending…" : mode === "public" ? "Request quotes" : "Create request"}
      </Button>
    </form>
  )
}
