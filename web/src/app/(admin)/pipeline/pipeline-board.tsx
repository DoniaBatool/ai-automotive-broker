"use client"

import Link from "next/link"
import { AlertTriangle, ClipboardCheck, Clock, FolderOpen, MessageSquareReply, Plus, RotateCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { StageBadge } from "@/components/crm/badges"
import { Avatar, ErrorState, LoadingBlock, PageHeader, StatCard } from "@/components/crm/states"
import { useApi } from "@/hooks/use-api"
import { formatCountdown, formatDate, formatMoney } from "@/lib/format"
import type { BoardColumn, RequestSummary, Stats } from "@/lib/types"
import { cn } from "@/lib/utils"

const COLUMN_DOT: Record<string, string> = {
  new: "text-slate-400",
  collecting: "text-sky-500",
  evaluating: "text-indigo-500",
  needs_review: "text-amber-500",
  winner_selected: "text-emerald-500",
  done: "text-emerald-700",
  closed: "text-slate-300",
}

function RequestCard({ r }: { r: RequestSummary }) {
  const open = r.status === "OUTREACH_SENT" || r.status === "COLLECTING"
  return (
    <Link
      href={`/requests/${r.request_id}`}
      className="group block rounded-xl border border-border/80 bg-card p-3.5 shadow-card transition-[border-color,box-shadow,transform] duration-200 ease-out hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-card-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring motion-reduce:hover:translate-y-0"
      data-testid="pipeline-card"
    >
      <p className="text-sm leading-snug font-semibold transition-colors duration-150 group-hover:text-primary">{r.vehicle}</p>
      <div className="mt-2 flex items-center gap-2">
        <Avatar name={r.customer_name} className="size-6 text-[0.625rem]" />
        <p className="truncate text-xs text-muted-foreground">{r.customer_name}</p>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border/70 pt-2.5 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1" title="Dealer replies">
          <MessageSquareReply className="size-3.5" aria-hidden /> {r.reply_count}
        </span>
        {r.best_price !== null ? (
          <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 font-semibold text-emerald-800">{formatMoney(r.best_price, r.best_currency)}</span>
        ) : null}
        {open ? (
          <span className="ml-auto inline-flex items-center gap-1 text-sky-700">
            <Clock className="size-3.5" aria-hidden /> {formatCountdown(r.deadline)}
          </span>
        ) : (
          <span className="ml-auto">{formatDate(r.created_at)}</span>
        )}
      </div>
      {r.status === "NEEDS_REVIEW" && r.review_reason ? (
        <p className="mt-2 rounded-lg bg-amber-50 px-2 py-1.5 text-xs break-words text-amber-900">{r.review_reason}</p>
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
        <dl className="stagger mb-7 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Open requests" value={stats.data.open_requests} icon={FolderOpen} tone="indigo" />
          <StatCard label="Needs review" value={stats.data.needs_review} icon={AlertTriangle} tone="amber" />
          <StatCard label="Quotes to review" value={stats.data.pending_quote_reviews} icon={ClipboardCheck} tone="sky" />
          <StatCard label="Replies (24h)" value={stats.data.replies_last_24h} icon={MessageSquareReply} tone="emerald" />
        </dl>
      ) : null}

      {board.error ? <ErrorState message={board.error.message} onRetry={board.reload} /> : null}
      {!board.data && board.loading ? <LoadingBlock rows={4} /> : null}

      {board.data ? (
        <div className="-mx-4 overflow-x-auto px-4 pb-4 lg:-mx-8 lg:px-8">
          <div className="stagger grid auto-cols-[minmax(264px,1fr)] grid-flow-col gap-4" role="list" aria-label="Pipeline stages">
            {board.data.map((col) => (
              <section
                key={col.key}
                role="listitem"
                aria-label={`${col.title}: ${col.count}`}
                className="flex min-h-44 flex-col rounded-2xl border border-border/70 bg-white/60 p-1.5 backdrop-blur-sm"
                data-testid={`column-${col.key}`}
              >
                <header className="flex items-center gap-2 px-2.5 py-2.5">
                  <span
                    className={cn("size-2 rounded-full bg-current", COLUMN_DOT[col.key], col.key === "collecting" && col.count > 0 && "live-dot")}
                    aria-hidden
                  />
                  <h2 className="flex-1 text-sm font-semibold">{col.title}</h2>
                  <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-semibold text-muted-foreground">{col.count}</span>
                </header>
                <div className="flex flex-1 flex-col gap-2 px-1 pb-1">
                  {col.cards.length ? (
                    col.cards.map((r) => <RequestCard key={r.request_id} r={r} />)
                  ) : (
                    <p className="m-1 rounded-xl border border-dashed border-input/80 px-1 py-6 text-center text-xs text-muted-foreground">Nothing here</p>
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
