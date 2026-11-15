"use client"

import Link from "next/link"
import { useState } from "react"
import { toast } from "sonner"
import { AlertTriangle, Check, Loader2, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { StageBadge } from "@/components/crm/badges"
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/crm/states"
import { useApi } from "@/hooks/use-api"
import { api, ApiError } from "@/lib/api"
import { formatDateTime } from "@/lib/format"
import { SUPPORTED_CURRENCIES } from "@/lib/validation"
import type { ReviewQueue, ReviewQuote } from "@/lib/types"

function QuoteReviewCard({ quote, onDone }: { quote: ReviewQuote; onDone: () => void }) {
  const [price, setPrice] = useState(quote.price !== null ? String(quote.price) : "")
  const [currency, setCurrency] = useState(quote.currency ?? "")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null)
  const priceOk = Number(price) > 0 && Boolean(currency)

  async function act(action: "approve" | "reject") {
    setBusy(action)
    try {
      const corrections: Record<string, unknown> = {}
      if (action === "approve") {
        if (Number(price) !== quote.price) corrections.price = Number(price)
        if (currency !== (quote.currency ?? "")) corrections.currency = currency
      }
      await api(`/admin/quotes/${quote.id}/review`, {
        method: "POST",
        body: { action, corrections: Object.keys(corrections).length ? corrections : null, note: note || null },
      })
      toast.success(action === "approve" ? "Quote approved — re-evaluate the request to use it" : "Quote rejected")
      onDone()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Something went wrong")
      setBusy(null)
    }
  }

  return (
    <Card data-testid="review-quote" className="border-l-4 border-l-amber-400">
      <CardHeader className="gap-1">
        <CardTitle className="text-base">{quote.dealer_name}</CardTitle>
        <p className="text-sm text-muted-foreground">
          {quote.dealer_email} · for{" "}
          <Link href={`/requests/${quote.request_id}`} className="text-primary hover:underline">{quote.request_vehicle}</Link>
          {quote.received_at ? ` · ${formatDateTime(quote.received_at)}` : ""}
        </p>
        {quote.review_reason ? (
          <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm break-words text-amber-950 ring-1 ring-amber-200">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden />
            <span className="min-w-0">Why: {quote.review_reason}</span>
          </p>
        ) : null}
      </CardHeader>
      <CardContent className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="mb-1 text-xs font-medium text-muted-foreground">Dealer&apos;s reply</p>
          <pre className="max-h-56 overflow-auto rounded-xl border bg-muted/50 p-3 font-sans text-sm whitespace-pre-wrap">
            {quote.reply_text || "(no text)"}
          </pre>
        </div>
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-2">
            <div className="col-span-2 space-y-1.5">
              <Label htmlFor={`price-${quote.id}`}>Price</Label>
              <Input id={`price-${quote.id}`} type="number" min={0} step="any" value={price} onChange={(e) => setPrice(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor={`cur-${quote.id}`}>Currency</Label>
              <select id={`cur-${quote.id}`} className="h-9 w-full rounded-md border border-input bg-card px-2 text-sm"
                value={currency} onChange={(e) => setCurrency(e.target.value)}>
                <option value="">—</option>
                {SUPPORTED_CURRENCIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`note-${quote.id}`}>Note <span className="font-normal text-muted-foreground">(optional)</span></Label>
            <Input id={`note-${quote.id}`} placeholder="e.g. confirmed by phone" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <p className="text-xs text-muted-foreground">
            Approving does not pick a winner. Python re-checks the quote when the request is evaluated.
          </p>
          <div className="flex gap-2">
            <Button size="sm" disabled={busy !== null || !priceOk} onClick={() => act("approve")}>
              {busy === "approve" ? <Loader2 className="animate-spin" aria-hidden /> : <Check aria-hidden />} Approve
            </Button>
            <Button size="sm" variant="outline" className="text-destructive" disabled={busy !== null} onClick={() => act("reject")}>
              {busy === "reject" ? <Loader2 className="animate-spin" aria-hidden /> : <X aria-hidden />} Reject
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

export function ReviewQueueView() {
  const queue = useApi<ReviewQueue>("/admin/review-queue")
  const empty = queue.data && queue.data.quotes.length === 0 && queue.data.requests.length === 0

  return (
    <div className="rise-in space-y-8">
      <PageHeader title="Review queue" description="Quotes the AI could not read with confidence, and requests that need your decision." />
      {queue.error ? <ErrorState message={queue.error.message} onRetry={queue.reload} /> : null}
      {!queue.data && queue.loading ? <LoadingBlock rows={4} /> : null}
      {empty ? <EmptyState title="All clear" hint="Nothing is waiting for review." /> : null}

      {queue.data && queue.data.quotes.length > 0 ? (
        <section aria-labelledby="quotes-heading" className="space-y-3">
          <h2 id="quotes-heading" className="text-lg font-semibold">Quotes to check ({queue.data.quotes.length})</h2>
          {queue.data.quotes.map((q) => <QuoteReviewCard key={q.id} quote={q} onDone={queue.reload} />)}
        </section>
      ) : null}

      {queue.data && queue.data.requests.length > 0 ? (
        <section aria-labelledby="requests-heading" className="space-y-3">
          <h2 id="requests-heading" className="text-lg font-semibold">Requests waiting for a decision ({queue.data.requests.length})</h2>
          <ul className="divide-y overflow-hidden rounded-2xl border border-border/80 bg-card shadow-card">
            {queue.data.requests.map((r) => (
              <li key={r.request_id}>
                <Link href={`/requests/${r.request_id}`} className="flex flex-wrap items-center gap-3 px-4 py-3 transition-colors duration-150 hover:bg-accent/50">
                  <span className="font-medium">{r.vehicle}</span>
                  <span className="text-sm text-muted-foreground">{r.customer_name}</span>
                  <StageBadge stage={r.status} />
                  <span className="text-sm text-amber-900">{r.review_reason}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  )
}
