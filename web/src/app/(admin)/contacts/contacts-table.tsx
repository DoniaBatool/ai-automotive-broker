"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { Search } from "lucide-react"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Pager } from "@/components/crm/pager"
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/crm/states"
import { useApi } from "@/hooks/use-api"
import { useDebounce } from "@/hooks/use-debounce"
import { qs } from "@/lib/api"
import { formatDate } from "@/lib/format"
import type { Contact, Page } from "@/lib/types"

const PAGE_SIZE = 25

export function ContactsTable() {
  const router = useRouter()
  const [q, setQ] = useState("")
  const [page, setPage] = useState(1)
  const debouncedQ = useDebounce(q)
  const list = useApi<Page<Contact>>(`/admin/contacts${qs({ q: debouncedQ, page, page_size: PAGE_SIZE })}`)

  return (
    <div className="rise-in">
      <PageHeader title="Contacts" description="Customers who asked for a vehicle. One contact per email address." />
      <div className="relative mb-4 max-w-md">
        <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
        <Input className="pl-8" placeholder="Search name, email or phone…" aria-label="Search contacts" value={q}
          onChange={(e) => { setQ(e.target.value); setPage(1) }} />
      </div>
      {list.error ? <ErrorState message={list.error.message} onRetry={list.reload} /> : null}
      {!list.data && list.loading ? <LoadingBlock /> : null}
      {list.data && list.data.items.length === 0 ? (
        <EmptyState title={q ? "No contacts match" : "No contacts yet"} hint={q ? "Try a different search." : "Contacts are created from the request form."} />
      ) : null}
      {list.data && list.data.items.length > 0 ? (
        <div className="overflow-hidden rounded-2xl border border-border/80 bg-card shadow-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Phone</TableHead>
                <TableHead className="text-right">Requests</TableHead>
                <TableHead>Since</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.data.items.map((c) => (
                <TableRow key={c.id} className="cursor-pointer" onClick={() => router.push(`/contacts/${c.id}`)}>
                  <TableCell>
                    <Link href={`/contacts/${c.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>{c.full_name}</Link>
                  </TableCell>
                  <TableCell>{c.email}</TableCell>
                  <TableCell>{c.phone ?? "—"}</TableCell>
                  <TableCell className="text-right">{c.request_count}</TableCell>
                  <TableCell className="text-muted-foreground">{formatDate(c.created_at)}</TableCell>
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
