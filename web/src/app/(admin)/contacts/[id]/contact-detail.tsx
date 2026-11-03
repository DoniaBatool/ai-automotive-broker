"use client"

import Link from "next/link"
import { useParams } from "next/navigation"
import { useState } from "react"
import { toast } from "sonner"
import { ArrowLeft, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { StageBadge } from "@/components/crm/badges"
import { ErrorState, LoadingBlock } from "@/components/crm/states"
import { Timeline } from "@/components/crm/timeline"
import { useApi } from "@/hooks/use-api"
import { api, ApiError } from "@/lib/api"
import { formatDate, formatMoney } from "@/lib/format"
import type { Contact, ContactDetail, TimelineEvent } from "@/lib/types"

export function ContactDetailView() {
  const { id } = useParams<{ id: string }>()
  const detail = useApi<ContactDetail>(`/admin/contacts/${id}`)
  const timeline = useApi<TimelineEvent[]>(`/admin/contacts/${id}/timeline`)
  const c = detail.data?.contact

  if (detail.error && !detail.data) return <ErrorState message={detail.error.message} onRetry={detail.reload} />
  if (!detail.data || !c) return <LoadingBlock rows={6} />

  const refresh = () => {
    detail.reload()
    timeline.reload()
  }

  return (
    <div className="rise-in space-y-6">
      <Link href="/contacts" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden /> Contacts
      </Link>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{c.full_name}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{c.email} · contact since {formatDate(c.created_at)}</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <Card>
            <CardHeader><CardTitle className="text-base">Requests</CardTitle></CardHeader>
            <CardContent>
              {detail.data.requests.length === 0 ? (
                <p className="text-sm text-muted-foreground">No requests.</p>
              ) : (
                <ul className="divide-y">
                  {detail.data.requests.map((r) => (
                    <li key={r.request_id}>
                      <Link href={`/requests/${r.request_id}`} className="flex flex-wrap items-center gap-3 py-2 hover:bg-muted/50">
                        <span className="font-medium">{r.vehicle}</span>
                        <StageBadge stage={r.status} />
                        <span className="text-sm text-muted-foreground">{formatDate(r.created_at)}</span>
                        {r.best_price !== null ? <span className="text-sm">{formatMoney(r.best_price, r.best_currency)}</span> : null}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle className="text-base">Details</CardTitle></CardHeader>
            <CardContent>
              <ContactForm key={c.updated_at} contact={c} onSaved={refresh} />
            </CardContent>
          </Card>
        </div>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-base">Timeline</CardTitle></CardHeader>
          <CardContent>{timeline.data ? <Timeline events={timeline.data} /> : <LoadingBlock rows={3} />}</CardContent>
        </Card>
      </div>
    </div>
  )
}

function ContactForm({ contact: c, onSaved }: { contact: Contact; onSaved: () => void }) {
  const [form, setForm] = useState({ full_name: c.full_name, email: c.email, phone: c.phone ?? "", notes: c.notes ?? "" })
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const id = c.id

  async function save(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErrors({})
    try {
      await api(`/admin/contacts/${id}`, {
        method: "PATCH",
        body: { full_name: form.full_name.trim(), email: form.email.trim(), phone: form.phone.trim() || null, notes: form.notes.trim() || null },
      })
      toast.success("Contact saved")
      onSaved()
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors)
        toast.error(err.message)
      }
    } finally {
      setBusy(false)
    }
  }

  const field = (key: keyof typeof form) => ({
    id: `contact-${key}`,
    value: form[key],
    "aria-invalid": errors[key] ? true : undefined,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm((f) => ({ ...f, [key]: e.target.value })),
  })

  return (
              <form onSubmit={save} className="grid gap-4 sm:grid-cols-2" noValidate>
                <div className="space-y-1.5">
                  <Label htmlFor="contact-full_name">Name</Label>
                  <Input {...field("full_name")} />
                  {errors.full_name ? <p className="text-xs text-destructive">{errors.full_name}</p> : null}
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="contact-email">Email</Label>
                  <Input type="email" {...field("email")} />
                  {errors.email ? <p className="text-xs text-destructive">{errors.email}</p> : null}
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="contact-phone">Phone</Label>
                  <Input type="tel" {...field("phone")} />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="contact-notes">Notes</Label>
                  <Textarea rows={3} {...field("notes")} />
                </div>
                <div className="sm:col-span-2">
                  <Button type="submit" disabled={busy}>{busy ? <Loader2 className="animate-spin" aria-hidden /> : null} Save</Button>
                </div>
              </form>
  )
}
