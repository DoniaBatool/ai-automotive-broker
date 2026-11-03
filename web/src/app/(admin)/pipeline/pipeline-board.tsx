"use client"

import Link from "next/link"
import { Clock, MessageSquareReply, Plus, RotateCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { StageBadge } from "@/components/crm/badges"
import { ErrorState, LoadingBlock, PageHeader } from "@/components/crm/states"
import { useApi } from "@/hooks/use-api"
import { formatCountdown, formatDate, formatMoney } from "@/lib/format"
import type { BoardColumn, RequestSummary, Stats } from "@/lib/types"
import { cn } from "@/lib/utils"

const COLUMN_ACCENT: Record<string, string> = {
  new: "border-t-slate-400",
  collecting: "border-t-sky-500",
  evaluating: "border-t-indigo-500",
  needs_review: "border-t-amber-500",
  winner_selected: "border-t-emerald-500",
  done: "border-t-emerald-700",
  closed: "border-t-slate-300",
}

function RequestCard({ r }: { r: RequestSummary }) {
  const open = r.status === "OUTREACH_SENT" || r.status === "COLLECTING"
  return (
    <Link
      href={`/requests/${r.request_id}`}
      className="block rounded-md border bg-card p-3 shadow-xs transition-[border-color,box-shadow] duration-150 hover:border-primary/40 hover:shadow-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      data-testid="pipeline-card"
    >
      <p className="text-sm leading-snug font-medium">{r.vehicle}</p>
      <p className="mt-0.5 truncate text-xs text-muted-foreground">{r.customer_name}</p>
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1" title="Dealer replies">
          <MessageSquareReply className="size-3.5" aria-hidden /> {r.reply_count}
        </span>
        {r.best_price !== null ? (
          <span className="font-medium text-foreground">{formatMoney(r.best_price, r.best_currency)}</span>
        ) : null}
        {open ? (
          <span className="inline-flex items-center gap-1">
            <Clock className="size-3.5" aria-hidden /> {formatCountdown(r.deadline)}
          </span>
        ) : (
          <span>{formatDate(r.created_at)}</span>
        )}
      </div>
      {r.status === "NEEDS_REVIEW" && r.review_reason ? (
        <p className="mt-2 rounded bg-amber-50 px-2 py-1 text-xs break-words text-amber-900">{r.review_reason}</p>
      ) : null}
      {r.status !== "NEEDS_REVIEW" && (r.status === "FAILED" || r.status === "CANCELLED" || r.status === "NO_VALID_QUOTES") ? (
        <StageBadge stage={r.status} className="mt-2" />
      ) : null}
    </Link>
  )
}

export function PipelineBoard() {
  const board = useApi<BoardColumn[]>("/admin/pipeline")
  const stats = useApi<Stats>("/admin/stats")

  return (
    <div className="rise-in">
      <PageHeader
        title="Pipeline"
        description="Every vehicle request, by stage. Stages move automatically; open a card to act on it."
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => { board.reload(); stats.reload() }} disabled={board.loading}>
              <RotateCw className={cn(board.loading && "animate-spin")} aria-hidden /> Refresh
            </Button>
            <Button asChild size="sm">
              <Link href="/requests/new"><Plus aria-hidden /> New request</Link>
            </Button>
          </>
        }
      />

      {stats.data ? (
        <dl className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            ["Open requests", stats.data.open_requests],
            ["Needs review", stats.data.needs_review],
            ["Quotes to review", stats.data.pending_quote_reviews],
            ["Replies (24h)", stats.data.replies_last_24h],
          ].map(([label, value]) => (
            <div key={label} className="rounded-lg border bg-card px-4 py-3">
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="text-2xl font-semibold">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {board.error ? <ErrorState message={board.error.message} onRetry={board.reload} /> : null}
      {!board.data && board.loading ? <LoadingBlock rows={4} /> : null}

      {board.data ? (
        <div className="-mx-4 overflow-x-auto px-4 pb-4 lg:-mx-8 lg:px-8">
          <div className="grid auto-cols-[minmax(240px,1fr)] grid-flow-col gap-3" role="list" aria-label="Pipeline stages">
            {board.data.map((col) => (
              <section
                key={col.key}
                role="listitem"
                aria-label={`${col.title}: ${col.count}`}
                className={cn("flex min-h-40 flex-col rounded-lg border border-t-4 bg-muted/60", COLUMN_ACCENT[col.key])}
                data-testid={`column-${col.key}`}
              >
                <header className="flex items-center justify-between px-3 py-2">
                  <h2 className="text-sm font-semibold">{col.title}</h2>
                  <span className="rounded-full bg-card px-2 text-xs font-medium text-muted-foreground">{col.count}</span>
                </header>
                <div className="flex flex-1 flex-col gap-2 px-2 pb-2">
                  {col.cards.length ? (
                    col.cards.map((r) => <RequestCard key={r.request_id} r={r} />)
                  ) : (
                    <p className="px-1 py-4 text-center text-xs text-muted-foreground">Nothing here</p>
                  )}
                  {col.count > col.cards.length ? (
                    <Link href={`/requests?stage=${col.stages.join(",")}`} className="px-1 text-xs text-primary hover:underline">
                      View all {col.count}
                    </Link>
                  ) : null}
                </div>
              </section>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  )
}
