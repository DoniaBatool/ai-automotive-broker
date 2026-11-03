"use client"

import { useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api, ApiError } from "@/lib/api"
import type { Dealer } from "@/lib/types"

export interface DealerFormValues {
  name: string
  sales_email: string
  contact_name: string
  phone: string
  address: string
  makes: string
  notes: string
}

export function dealerToForm(d?: Dealer | null): DealerFormValues {
  return {
    name: d?.name ?? "",
    sales_email: d?.sales_email ?? "",
    contact_name: d?.contact_name ?? "",
    phone: d?.phone ?? "",
    address: d?.address ?? "",
    makes: (d?.makes ?? []).join(", "),
    notes: d?.notes ?? "",
  }
}

/** "Toyota, honda ,Toyota" -> ["Toyota", "honda"] (case-insensitive de-dupe; the API does the same). */
export function parseMakes(raw: string): string[] {
  const seen = new Map<string, string>()
  for (const part of raw.split(",")) {
    const m = part.trim()
    if (m && !seen.has(m.toLowerCase())) seen.set(m.toLowerCase(), m)
  }
  return [...seen.values()]
}

export function validateDealer(v: DealerFormValues): Record<string, string> {
  const e: Record<string, string> = {}
  if (!v.name.trim()) e.name = "Dealer name is required"
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.sales_email.trim())) e.sales_email = "Enter the dealer's sales email"
  return e
}

export function DealerForm({ dealer, onSaved, submitLabel }: { dealer?: Dealer | null; onSaved: (d: Dealer) => void; submitLabel: string }) {
  const [values, setValues] = useState<DealerFormValues>(dealerToForm(dealer))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const bind = (key: keyof DealerFormValues) => ({
    id: `dealer-${key}`,
    value: values[key],
    "aria-invalid": errors[key] ? true : undefined,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setValues((v) => ({ ...v, [key]: e.target.value })),
  })

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    const found = validateDealer(values)
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length) return
    setBusy(true)
    const body = {
      name: values.name.trim(),
      sales_email: values.sales_email.trim(),
      contact_name: values.contact_name.trim() || null,
      phone: values.phone.trim() || null,
      address: values.address.trim() || null,
      makes: parseMakes(values.makes),
      notes: values.notes.trim() || null,
    }
    try {
      const saved = dealer
        ? await api<Dealer>(`/admin/dealers/${dealer.id}`, { method: "PATCH", body })
        : await api<Dealer>("/admin/dealers", { method: "POST", body })
      onSaved(saved)
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors)
        setFormError(err.message)
      } else setFormError("Could not reach the server")
    } finally {
      setBusy(false)
    }
  }

  const err = (k: string) => (errors[k] ? <p className="text-xs text-destructive" role="alert">{errors[k]}</p> : null)

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4" aria-label="Dealer form">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="dealer-name">Dealer name <span className="text-destructive" aria-hidden>*</span></Label>
          <Input {...bind("name")} />
          {err("name")}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="dealer-sales_email">Sales email <span className="text-destructive" aria-hidden>*</span></Label>
          <Input type="email" {...bind("sales_email")} />
          {err("sales_email")}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="dealer-contact_name">Contact name</Label>
          <Input {...bind("contact_name")} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="dealer-phone">Phone</Label>
          <Input type="tel" {...bind("phone")} />
        </div>
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="dealer-address">Address</Label>
          <Input {...bind("address")} />
        </div>
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="dealer-makes">Brands sold</Label>
          <Input placeholder="e.g. Toyota, Honda" {...bind("makes")} />
          <p className="text-xs text-muted-foreground">
            Stored for later. Right now every active dealer gets every request.
          </p>
        </div>
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="dealer-notes">Notes</Label>
          <Textarea rows={3} {...bind("notes")} />
        </div>
      </div>
      {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
      <Button type="submit" disabled={busy}>
        {busy ? <Loader2 className="animate-spin" aria-hidden /> : null} {submitLabel}
      </Button>
    </form>
  )
}
