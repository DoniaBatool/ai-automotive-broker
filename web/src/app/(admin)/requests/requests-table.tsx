"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"
import { Plus, Search } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { StageBadge } from "@/components/crm/badges"
import { Pager } from "@/components/crm/pager"
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/crm/states"
import { useApi } from "@/hooks/use-api"
import { useDebounce } from "@/hooks/use-debounce"
import { qs } from "@/lib/api"
import { formatDateTime, formatMoney, STAGE_LABEL } from "@/lib/format"
import type { Page, RequestSummary, Stage } from "@/lib/types"

const PAGE_SIZE = 25

export function RequestsTable() {
  const router = useRouter()
  const params = useSearchParams()
  const [q, setQ] = useState(params.get("q") ?? "")
  const [stage, setStage] = useState(params.get("stage") ?? "")
  const [page, setPage] = useState(1)
  const debouncedQ = useDebounce(q)
  const list = useApi<Page<RequestSummary>>(
    `/admin/requests${qs({ q: debouncedQ, stage, page, page_size: PAGE_SIZE })}`,
  )

  return (
    <div className="rise-in">
      <PageHeader
        title="Requests"
        description="All vehicle requests. Search by customer, vehicle or reference."
        actions={<Button asChild size="sm"><Link href="/requests/new"><Plus aria-hidden /> New request</Link></Button>}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-60 flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input className="pl-8" placeholder="Search…" aria-label="Search requests" value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1) }} />
        </div>
        <select
          aria-label="Filter by stage"
          className="h-9 rounded-md border border-input bg-card px-3 text-sm"
          value={stage}
          onChange={(e) => { setStage(e.target.value); setPage(1); router.replace(`/requests${qs({ stage: e.target.value })}`) }}
        >
          <option value="">All stages</option>
          {stage && !(stage in STAGE_LABEL) ? <option value={stage}>Selected stages</option> : null}
          {(Object.keys(STAGE_LABEL) as Stage[]).map((s) => (
            <option key={s} value={s}>{STAGE_LABEL[s]}</option>
          ))}
        </select>
      </div>

      {list.error ? <ErrorState message={list.error.message} onRetry={list.reload} /> : null}
      {!list.data && list.loading ? <LoadingBlock /> : null}
      {list.data && list.data.items.length === 0 ? (
        <EmptyState title="No requests found" hint={q || stage ? "Try a different search or stage." : "New requests from the public form will show up here."} />
      ) : null}
      {list.data && list.data.items.length > 0 ? (
        <div className="overflow-hidden rounded-2xl border border-border/80 bg-card shadow-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Vehicle</TableHead>
                <TableHead>Customer</TableHead>
                <TableHead>Stage</TableHead>
                <TableHead className="text-right">Replies</TableHead>
                <TableHead className="text-right">Best quote</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.data.items.map((r) => (
                <TableRow key={r.request_id} className="cursor-pointer" onClick={() => router.push(`/requests/${r.request_id}`)}>
                  <TableCell>
                    <Link href={`/requests/${r.request_id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
                      {r.vehicle}
                    </Link>
                    <div className="font-mono text-xs text-muted-foreground">{r.request_id}</div>
                  </TableCell>
                  <TableCell>{r.customer_name}</TableCell>
                  <TableCell><StageBadge stage={r.status} /></TableCell>
                  <TableCell className="text-right">{r.reply_count}</TableCell>
                  <TableCell className="text-right">{formatMoney(r.best_price, r.best_currency)}</TableCell>
                  <TableCell className="whitespace-nowrap text-muted-foreground">{formatDateTime(r.created_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : null}
      {list.data ? <Pager page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={setPage} /> : null}
    </div>
  )
}
