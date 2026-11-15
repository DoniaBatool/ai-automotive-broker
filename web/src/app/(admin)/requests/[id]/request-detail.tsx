"use client"

import Link from "next/link"
import { useParams } from "next/navigation"
import { useMemo, useState } from "react"
import { toast } from "sonner"
import {
  AlertTriangle, ArrowLeft, Ban, CarFront, Crown, FileText, History, Loader2, Mail, Mails, RefreshCcw, Scale, UserRound, XCircle,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { QuoteStatusBadge, StageBadge, ToneBadge } from "@/components/crm/badges"
import { StageProgress } from "@/components/crm/stage-progress"
import { Avatar, ErrorState, LoadingBlock } from "@/components/crm/states"
import { Timeline } from "@/components/crm/timeline"
import { useApi } from "@/hooks/use-api"
import { api, ApiError } from "@/lib/api"
import { CONDITION_LABEL, formatCountdown, formatDate, formatDateTime, formatMoney } from "@/lib/format"
import type { Quote, RequestDetail, TimelineEvent } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Quotes for the side-by-side table: comparable ones first, cheapest first. */
export function sortQuotes(quotes: Quote[]): Quote[] {
  const rank = (q: Quote) =>
    q.status === "WINNER" ? 0 : ["VALIDATED", "NOT_WINNER"].includes(q.status) ? 1 : q.status === "EXTRACTED" ? 2 : 3
  const price = (q: Quote) => q.normalized_price ?? q.price ?? Number.POSITIVE_INFINITY
  return [...quotes].sort((a, b) => rank(a) - rank(b) || price(a) - price(b) || a.id - b.id)
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-sm break-words">{children || "—"}</dd>
    </div>
  )
}

function SectionTitle({ icon: Icon, children }: { icon: typeof Mail; children: React.ReactNode }) {
  return (
    <CardTitle className="flex items-center gap-2.5 text-base">
      <span className="flex size-8 items-center justify-center rounded-lg bg-accent text-accent-foreground">
        <Icon className="size-4" aria-hidden />
      </span>
      {children}
    </CardTitle>
  )
}

type Confirm =
  | { kind: "cancel" }
  | { kind: "close" }
  | { kind: "pick"; quote: Quote }
  | null

export function RequestDetailView() {
  const { id } = useParams<{ id: string }>()
  const detail = useApi<RequestDetail>(`/admin/requests/${id}`)
  const timeline = useApi<TimelineEvent[]>(`/admin/requests/${id}/timeline`)
  const [confirm, setConfirm] = useState<Confirm>(null)
  const [reason, setReason] = useState("")
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState("")

  const quotes = useMemo(() => sortQuotes(detail.data?.quotes ?? []), [detail.data])
  const r = detail.data
  const can = (a: string) => r?.allowed_actions.includes(a as never) ?? false

  function refresh() {
    detail.reload()
    timeline.reload()
  }

  async function run(label: string, fn: () => Promise<unknown>) {
    setBusy(true)
    try {
      await fn()
      toast.success(label)
      setConfirm(null)
      setReason("")
      refresh()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Something went wrong")
    } finally {
      setBusy(false)
    }
  }

  if (detail.error && !r) return <ErrorState message={detail.error.message} onRetry={detail.reload} />
  if (!r) return <LoadingBlock rows={8} />

  const windowOpen = r.status === "OUTREACH_SENT" || r.status === "COLLECTING"

  return (
    <div className="rise-in space-y-6">
      <Link href="/pipeline" className="inline-flex items-center gap-1 rounded-md text-sm text-muted-foreground transition-colors duration-150 hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden /> Pipeline
      </Link>

      <div className="rounded-2xl border border-border/80 bg-card p-5 shadow-card sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <span className="brand-gradient hidden size-12 shrink-0 items-center justify-center rounded-2xl text-white shadow-[0_8px_20px_rgb(79_70_229/0.3)] sm:flex">
            <CarFront className="size-6" aria-hidden />
          </span>
          <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">{r.vehicle}</h1>
            <StageBadge stage={r.status} />
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            <span className="font-mono">{r.request_id}</span> · created {formatDateTime(r.created_at)}
            {r.source === "admin" ? " · entered by admin" : ""}
            {windowOpen ? ` · ${formatCountdown(r.deadline)}` : ""}
          </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("re_evaluate") ? (
            <Button variant="outline" size="sm" disabled={busy}
              onClick={() => run("Re-evaluated", () => api(`/admin/requests/${r.request_id}/re-evaluate`, { method: "POST" }))}>
              <RefreshCcw aria-hidden /> Re-evaluate
            </Button>
          ) : null}
          {can("close_no_winner") ? (
            <Button variant="outline" size="sm" onClick={() => setConfirm({ kind: "close" })}>
              <XCircle aria-hidden /> Close without winner
            </Button>
          ) : null}
          {can("cancel") ? (
            <Button variant="outline" size="sm" className="text-destructive" onClick={() => setConfirm({ kind: "cancel" })}>
              <Ban aria-hidden /> Cancel request
            </Button>
          ) : null}
        </div>
      </div>
      <div className="mt-6 border-t border-border/70 pt-5">
        <StageProgress stage={r.status} />
      </div>
      </div>

      {r.status === "NEEDS_REVIEW" ? (
        <div role="status" className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
          <p className="flex items-center gap-2 font-semibold"><AlertTriangle className="size-4 text-amber-600" aria-hidden /> This request needs your decision</p>
          <p className="mt-0.5">{r.review_reason ?? "Check the quotes below."}</p>
          <p className="mt-1 text-amber-900/80">
            Review pending quotes in the review queue, then re-evaluate — or pick a winner from the valid quotes below.
          </p>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><SectionTitle icon={UserRound}>Customer</SectionTitle></CardHeader>
          <CardContent>
            <dl className="grid gap-3">
              <Detail label="Name">
                <span className="flex items-center gap-2">
                  <Avatar name={r.customer_name} />
                  <Link href={`/contacts/${r.contact_id}`} className="font-medium text-primary hover:underline">{r.customer_name}</Link>
                </span>
              </Detail>
              <Detail label="Email">{r.customer_email}</Detail>
              <Detail label="Phone">{r.customer_phone}</Detail>
            </dl>
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><SectionTitle icon={CarFront}>Request</SectionTitle></CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Detail label="Make / model">{`${r.vehicle_make} ${r.vehicle_model}`}</Detail>
              <Detail label="Year">{String(r.vehicle_year)}</Detail>
              <Detail label="Trim">{r.trim}</Detail>
              <Detail label="Condition">{CONDITION_LABEL[r.vehicle_condition]}</Detail>
              <Detail label="Colour">{r.preferred_colour}</Detail>
              <Detail label="Needed by">{r.needed_by ? formatDate(r.needed_by) : ""}</Detail>
              <Detail label="Budget">{r.budget !== null ? formatMoney(r.budget, r.budget_currency) : ""}</Detail>
              <Detail label="Outreach sent">{r.outreach_sent_at ? formatDateTime(r.outreach_sent_at) : ""}</Detail>
              <Detail label="Window closes">{r.deadline ? formatDateTime(r.deadline) : ""}</Detail>
            </dl>
            {r.required_features || r.other_requirements ? (
              <dl className="mt-3 grid gap-3 sm:grid-cols-2">
                <Detail label="Must-have features">{r.required_features}</Detail>
                <Detail label="Other requirements">{r.other_requirements}</Detail>
              </dl>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <SectionTitle icon={Scale}>Quotes side by side</SectionTitle>
          <p className="text-sm text-muted-foreground">
            The AI only reads the replies. Python checks every quote and picks the lowest valid one.
          </p>
        </CardHeader>
        <CardContent>
          {quotes.length === 0 ? (
            <p className="text-sm text-muted-foreground">No quotes yet.</p>
          ) : (
            <div className="overflow-hidden rounded-xl border border-border/80">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Dealer</TableHead>
                    <TableHead className="text-right">Price</TableHead>
                    <TableHead className="text-right">Compared as</TableHead>
                    <TableHead>Fees</TableHead>
                    <TableHead>Delivery</TableHead>
                    <TableHead>Status</TableHead>
                    {can("pick_winner") ? <TableHead><span className="sr-only">Action</span></TableHead> : null}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {quotes.map((q) => (
                    <TableRow key={q.id} className={cn(q.status === "WINNER" && "bg-emerald-50/80 shadow-[inset_3px_0_0_#10b981] hover:bg-emerald-50")} data-testid="quote-row">
                      <TableCell>
                        <div className="flex items-center gap-1.5 font-medium">
                          {q.status === "WINNER" ? <Crown className="size-4 text-amber-500" aria-label="Winner" /> : null}
                          {q.dealer_name}
                        </div>
                        <div className="text-xs text-muted-foreground">{q.dealer_email}</div>
                      </TableCell>
                      <TableCell className="text-right text-base font-semibold">{formatMoney(q.price, q.currency)}</TableCell>
                      <TableCell className="text-right text-muted-foreground">
                        {q.normalized_price !== null ? formatMoney(q.normalized_price, q.normalized_currency) : "—"}
                      </TableCell>
                      <TableCell>{q.additional_fees !== null ? formatMoney(q.additional_fees, q.currency) : "—"}</TableCell>
                      <TableCell className="max-w-40 truncate" title={q.delivery_time ?? undefined}>{q.delivery_time ?? "—"}</TableCell>
                      <TableCell>
                        <QuoteStatusBadge status={q.status} />
                        {q.invalid_reason || (q.needs_review && q.review_reason) ? (
                          <p className="mt-1 max-w-56 text-xs text-muted-foreground">{q.invalid_reason ?? q.review_reason}</p>
                        ) : null}
                      </TableCell>
                      {can("pick_winner") ? (
                        <TableCell className="text-right">
                          {["VALIDATED", "NOT_WINNER", "WINNER"].includes(q.status) ? (
                            <Button size="sm" variant="outline" onClick={() => setConfirm({ kind: "pick", quote: q })}>
                              Pick as winner
                            </Button>
                          ) : null}
                        </TableCell>
                      ) : null}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader><SectionTitle icon={Mails}>Emails</SectionTitle></CardHeader>
          <CardContent>
            <Tabs defaultValue="replies">
              <TabsList>
                <TabsTrigger value="replies">Dealer replies ({r.replies.length})</TabsTrigger>
                <TabsTrigger value="sent">Sent ({r.outbound_emails.length})</TabsTrigger>
              </TabsList>
              <TabsContent value="replies" className="mt-3 space-y-3">
                {r.replies.length === 0 ? <p className="text-sm text-muted-foreground">No replies yet.</p> : null}
                {r.replies.map((rep) => (
                  <details key={rep.id} className="group overflow-hidden rounded-xl border bg-card transition-colors duration-150 open:border-indigo-200">
                    <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-2.5 text-sm transition-colors duration-150 hover:bg-accent/40">
                      <Mail className="size-4 text-muted-foreground" aria-hidden />
                      <span className="font-medium">{rep.sender_email}</span>
                      <span className="text-muted-foreground">{formatDateTime(rep.received_at)}</span>
                      {rep.is_late ? <ToneBadge tone="attention">Late</ToneBadge> : null}
                      {rep.had_pdf ? <ToneBadge tone="neutral"><FileText className="size-3" aria-hidden /> PDF</ToneBadge> : null}
                      {rep.status === "ERROR" ? <ToneBadge tone="danger">Error</ToneBadge> : null}
                    </summary>
                    <pre className="max-h-72 overflow-auto border-t bg-muted/40 px-3 py-2 font-sans text-sm whitespace-pre-wrap">
                      {rep.clean_text || rep.error || "(empty)"}
                    </pre>
                  </details>
                ))}
              </TabsContent>
              <TabsContent value="sent" className="mt-3 space-y-3">
                {r.outbound_emails.length === 0 ? <p className="text-sm text-muted-foreground">Nothing sent yet.</p> : null}
                {r.outbound_emails.map((m) => (
                  <details key={m.id} className="overflow-hidden rounded-xl border bg-card transition-colors duration-150 open:border-indigo-200">
                    <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-2.5 text-sm transition-colors duration-150 hover:bg-accent/40">
                      <span className="font-medium">{m.kind === "OUTREACH" ? "Outreach" : "Winner notification"}</span>
                      <span className="text-muted-foreground">to {m.to_email}</span>
                      <ToneBadge tone={m.status === "SENT" ? "success" : m.status === "FAILED" ? "danger" : "neutral"}>{m.status}</ToneBadge>
                    </summary>
                    <div className="border-t bg-muted/40 px-3 py-2 text-sm">
                      <p className="font-medium">{m.subject}</p>
                      <pre className="mt-1 font-sans whitespace-pre-wrap">{m.body}</pre>
                      {m.error ? <p className="mt-1 text-xs text-destructive">{m.error}</p> : null}
                    </div>
                  </details>
                ))}
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><SectionTitle icon={History}>Timeline</SectionTitle></CardHeader>
          <CardContent className="space-y-4">
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault()
                if (!note.trim()) return
                void run("Note added", async () => {
                  await api(`/admin/requests/${r.request_id}/notes`, { method: "POST", body: { text: note } })
                  setNote("")
                })
              }}
            >
              <label htmlFor="note" className="sr-only">Add a note</label>
              <Textarea id="note" rows={2} placeholder="Add a note…" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button type="submit" size="sm" variant="secondary" disabled={busy || !note.trim()}>Add note</Button>
            </form>
            <div className="max-h-[42rem] overflow-y-auto pr-1">{timeline.data ? <Timeline events={timeline.data} /> : <LoadingBlock rows={3} />}</div>
          </CardContent>
        </Card>
      </div>

      <Dialog open={confirm !== null} onOpenChange={(o) => { if (!o) setConfirm(null) }}>
        <DialogContent>
          {confirm?.kind === "pick" ? (
            <>
              <DialogHeader>
                <DialogTitle>Pick {confirm.quote.dealer_name} as the winner?</DialogTitle>
                <DialogDescription>
                  {formatMoney(confirm.quote.price, confirm.quote.currency)}. The dealer gets the standard winner email
                  straight away, and the timeline records that you made this choice.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <DialogClose asChild><Button variant="outline">Back</Button></DialogClose>
                <Button disabled={busy} onClick={() => run("Winner picked and notified", () =>
                  api(`/admin/requests/${r.request_id}/resolve`, { method: "POST", body: { action: "pick_winner", quote_id: confirm.quote.id } }))}>
                  {busy ? <Loader2 className="animate-spin" aria-hidden /> : null} Pick winner
                </Button>
              </DialogFooter>
            </>
          ) : confirm ? (
            <>
              <DialogHeader>
                <DialogTitle>{confirm.kind === "cancel" ? "Cancel this request?" : "Close without a winner?"}</DialogTitle>
                <DialogDescription>
                  {confirm.kind === "cancel"
                    ? "The request stops here. No more emails go out for it."
                    : "No dealer is notified. The request is closed as 'No valid quotes'."}
                </DialogDescription>
              </DialogHeader>
              <label htmlFor="reason" className="text-sm font-medium">Reason (optional)</label>
              <Textarea id="reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
              <DialogFooter>
                <DialogClose asChild><Button variant="outline">Back</Button></DialogClose>
                <Button variant="destructive" disabled={busy}
                  onClick={() => run(confirm.kind === "cancel" ? "Request cancelled" : "Request closed", () =>
                    confirm.kind === "cancel"
                      ? api(`/admin/requests/${r.request_id}/cancel`, { method: "POST", body: { reason: reason || null } })
                      : api(`/admin/requests/${r.request_id}/resolve`, { method: "POST", body: { action: "close_no_winner", note: reason || null } }))}>
                  {busy ? <Loader2 className="animate-spin" aria-hidden /> : null}
                  {confirm.kind === "cancel" ? "Cancel request" : "Close request"}
                </Button>
              </DialogFooter>
            </>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  )
}
