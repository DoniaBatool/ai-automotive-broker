"use client"

import Link from "next/link"
import { useParams } from "next/navigation"
import { useState } from "react"
import { toast } from "sonner"
import { ArrowLeft, Power } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { QuoteStatusBadge, ToneBadge } from "@/components/crm/badges"
import { ErrorState, LoadingBlock } from "@/components/crm/states"
import { Timeline } from "@/components/crm/timeline"
import { DealerForm } from "@/components/forms/dealer-form"
import { useApi } from "@/hooks/use-api"
import { api, ApiError } from "@/lib/api"
import { formatDateTime, formatMoney } from "@/lib/format"
import type { DealerDetail, TimelineEvent } from "@/lib/types"

export function DealerDetailView() {
  const { id } = useParams<{ id: string }>()
  const detail = useApi<DealerDetail>(`/admin/dealers/${id}`)
  const timeline = useApi<TimelineEvent[]>(`/admin/dealers/${id}/timeline`)
  const [busy, setBusy] = useState(false)

  if (detail.error && !detail.data) return <ErrorState message={detail.error.message} onRetry={detail.reload} />
  if (!detail.data) return <LoadingBlock rows={6} />
  const { dealer, recent_quotes, wins } = detail.data
  const active = dealer.status === "active"

  async function toggle() {
    setBusy(true)
    try {
      await api(`/admin/dealers/${dealer.id}/${active ? "deactivate" : "reactivate"}`, { method: "POST" })
      toast.success(active ? `${dealer.name} deactivated` : `${dealer.name} is active again`)
      detail.reload()
      timeline.reload()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Something went wrong")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rise-in space-y-6">
      <Link href="/dealers" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden /> Dealers
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">{dealer.name}</h1>
            <ToneBadge tone={active ? "success" : "muted"}>{active ? "Active" : "Inactive"}</ToneBadge>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {wins} win{wins === 1 ? "" : "s"} · {recent_quotes.length} recent quote{recent_quotes.length === 1 ? "" : "s"}
          </p>
        </div>
        <Button variant="outline" size="sm" disabled={busy} onClick={toggle} className={active ? "text-destructive" : undefined}>
          <Power aria-hidden /> {active ? "Deactivate" : "Reactivate"}
        </Button>
      </div>
      {!active ? (
        <p className="rounded-md border bg-muted px-3 py-2 text-sm text-muted-foreground">
          Inactive dealers get no new requests and their quotes are not compared.
        </p>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader><CardTitle className="text-base">Details</CardTitle></CardHeader>
          <CardContent>
            <DealerForm key={dealer.updated_at} dealer={dealer} submitLabel="Save changes"
              onSaved={() => { toast.success("Saved"); detail.reload(); timeline.reload() }} />
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-base">Activity</CardTitle></CardHeader>
          <CardContent>{timeline.data ? <Timeline events={timeline.data} /> : <LoadingBlock rows={3} />}</CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader><CardTitle className="text-base">Recent quotes</CardTitle></CardHeader>
        <CardContent>
          {recent_quotes.length === 0 ? (
            <p className="text-sm text-muted-foreground">No quotes from this dealer yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Vehicle</TableHead>
                  <TableHead className="text-right">Price</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Received</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {recent_quotes.map((q) => (
                  <TableRow key={q.id}>
                    <TableCell><Link href={`/requests/${q.request_id}`} className="hover:underline">{q.vehicle}</Link></TableCell>
                    <TableCell className="text-right">{formatMoney(q.price, q.currency)}</TableCell>
                    <TableCell><QuoteStatusBadge status={q.status} /></TableCell>
                    <TableCell className="text-muted-foreground">{formatDateTime(q.received_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
