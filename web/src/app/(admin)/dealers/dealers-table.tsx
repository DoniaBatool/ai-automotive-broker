"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { Plus, Search } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ToneBadge } from "@/components/crm/badges"
import { Pager } from "@/components/crm/pager"
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/crm/states"
import { useApi } from "@/hooks/use-api"
import { useDebounce } from "@/hooks/use-debounce"
import { qs } from "@/lib/api"
import type { Dealer, Page } from "@/lib/types"

const PAGE_SIZE = 50

export function DealersTable() {
  const router = useRouter()
  const [q, setQ] = useState("")
  const [status, setStatus] = useState("")
  const [page, setPage] = useState(1)
  const debouncedQ = useDebounce(q)
  const list = useApi<Page<Dealer>>(`/admin/dealers${qs({ q: debouncedQ, status, page, page_size: PAGE_SIZE })}`)

  return (
    <div className="rise-in">
      <PageHeader
        title="Dealers"
        description="The dealers who receive every request. Deactivate a dealer instead of deleting them."
        actions={<Button asChild size="sm"><Link href="/dealers/new"><Plus aria-hidden /> New dealer</Link></Button>}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-60 flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input className="pl-8" placeholder="Search name or email…" aria-label="Search dealers" value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1) }} />
        </div>
        <select aria-label="Filter by status" className="h-9 rounded-md border border-input bg-card px-3 text-sm"
          value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All dealers</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
      </div>
      {list.error ? <ErrorState message={list.error.message} onRetry={list.reload} /> : null}
      {!list.data && list.loading ? <LoadingBlock /> : null}
      {list.data && list.data.items.length === 0 ? (
        <EmptyState
          title={q || status ? "No dealers match" : "No dealers yet"}
          hint={q || status ? "Try a different search." : "Add your first dealer so requests have someone to go to."}
          action={!q && !status ? <Button asChild size="sm"><Link href="/dealers/new"><Plus aria-hidden /> New dealer</Link></Button> : undefined}
        />
      ) : null}
      {list.data && list.data.items.length > 0 ? (
        <div className="overflow-hidden rounded-2xl border border-border/80 bg-card shadow-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Dealer</TableHead>
                <TableHead>Sales email</TableHead>
                <TableHead>Contact</TableHead>
                <TableHead>Brands</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.data.items.map((d) => (
                <TableRow key={d.id} className="cursor-pointer" onClick={() => router.push(`/dealers/${d.id}`)}>
                  <TableCell>
                    <Link href={`/dealers/${d.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>{d.name}</Link>
                  </TableCell>
                  <TableCell>{d.sales_email}</TableCell>
                  <TableCell>{d.contact_name ?? "—"}</TableCell>
                  <TableCell className="max-w-48 truncate">{d.makes?.join(", ") || "—"}</TableCell>
                  <TableCell>
                    <ToneBadge tone={d.status === "active" ? "success" : "muted"}>{d.status === "active" ? "Active" : "Inactive"}</ToneBadge>
                  </TableCell>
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
