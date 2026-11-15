"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Suspense, useEffect, useState } from "react"
import { Car, ClipboardCheck, KanbanSquare, List, LogOut, Menu, ShieldCheck, Store, Users } from "lucide-react"
import { Avatar } from "@/components/crm/states"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { useApi } from "@/hooks/use-api"
import { api } from "@/lib/api"
import type { Admin, Stats } from "@/lib/types"
import { cn } from "@/lib/utils"

const NAV = [
  { href: "/pipeline", label: "Pipeline", icon: KanbanSquare },
  { href: "/requests", label: "Requests", icon: List },
  { href: "/review", label: "Review queue", icon: ClipboardCheck, badge: true },
  { href: "/contacts", label: "Contacts", icon: Users },
  { href: "/dealers", label: "Dealers", icon: Store },
] as const

type NavProps = { reviewCount: number; onNavigate?: () => void }

function NavLinksWithPath(props: NavProps) {
  return <NavList {...props} pathname={usePathname()} />
}

// usePathname() is request data: under Cache Components it must stream in
// behind Suspense; the fallback is the same nav without the active marker.
function NavLinks(props: NavProps) {
  return (
    <Suspense fallback={<NavList {...props} pathname="" />}>
      <NavLinksWithPath {...props} />
    </Suspense>
  )
}

function NavList({ reviewCount, onNavigate, pathname }: NavProps & { pathname: string }) {
  return (
    <nav aria-label="Main" className="flex flex-col gap-1">
      <p className="px-3 pb-1 text-[0.6875rem] font-semibold tracking-wider text-sidebar-muted/80 uppercase">Workspace</p>
      {NAV.map(({ href, label, icon: Icon, ...rest }) => {
        const active = pathname === href || pathname.startsWith(`${href}/`)
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300",
              active
                ? "bg-white/10 text-white shadow-[inset_0_0_0_1px_rgb(255_255_255/0.08)]"
                : "text-sidebar-muted hover:bg-white/5 hover:text-white",
            )}
          >
            {active ? <span className="brand-gradient absolute top-2 bottom-2 left-0 w-1 rounded-r-full" aria-hidden /> : null}
            <Icon className={cn("size-4 transition-colors duration-150", active ? "text-indigo-300" : "group-hover:text-indigo-300")} aria-hidden />
            <span className="flex-1">{label}</span>
            {"badge" in rest && reviewCount > 0 ? (
              <span className="rounded-full bg-amber-400 px-2 py-0.5 text-xs font-semibold text-slate-900" aria-label={`${reviewCount} waiting`}>
                {reviewCount}
              </span>
            ) : null}
          </Link>
        )
      })}
    </nav>
  )
}

function Brand() {
  return (
    <Link href="/pipeline" className="flex items-center gap-3 rounded-lg px-3 text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">
      <span className="brand-gradient flex size-9 items-center justify-center rounded-xl shadow-[0_6px_16px_rgb(79_70_229/0.45)]">
        <Car className="size-5" aria-hidden />
      </span>
      <span className="leading-tight">
        <span className="block font-semibold tracking-tight">Automotive Broker</span>
        <span className="block text-xs text-sidebar-muted">Quote CRM</span>
      </span>
    </Link>
  )
}

/** Fixed reminder of the product rule (CLAUDE.md "Architecture Rule"). */
function SidebarNote() {
  return (
    <div className="mt-auto rounded-xl border border-white/10 bg-white/5 p-3 text-xs leading-relaxed text-sidebar-muted">
      <p className="mb-1 flex items-center gap-1.5 font-medium text-sidebar-foreground">
        <ShieldCheck className="size-3.5 text-emerald-400" aria-hidden /> Rules decide, not AI
      </p>
      AI drafts the email and reads the replies. Fixed rules check every quote and pick the winner.
    </div>
  )
}

export function AdminShell({ children }: { children: React.ReactNode }) {
  const me = useApi<Admin>("/auth/me")
  const stats = useApi<Stats>("/admin/stats")
  const [open, setOpen] = useState(false)
  const reloadStats = stats.reload
  // Keep the sidebar badge fresh: new dealer replies arrive while the page is open.
  useEffect(() => {
    const id = window.setInterval(reloadStats, 30_000)
    return () => window.clearInterval(id)
  }, [reloadStats])
  const reviewCount = (stats.data?.needs_review ?? 0) + (stats.data?.pending_quote_reviews ?? 0)

  async function logout() {
    try {
      await api("/auth/logout", { method: "POST", redirectOn401: false })
    } finally {
      // Full page load on purpose: drops all in-memory admin data.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login")
    }
  }

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[256px_1fr]">
      <aside className="sidebar-surface hidden py-5 lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:gap-7 lg:px-3">
        <Brand />
        <NavLinks reviewCount={reviewCount} />
        <SidebarNote />
      </aside>
      <div className="app-canvas flex min-w-0 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border/70 bg-card/80 px-4 backdrop-blur-md lg:px-8">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="sidebar-surface w-64 border-none p-4">
              <SheetTitle className="sr-only">Menu</SheetTitle>
              <div className="flex h-full flex-col gap-6 pt-2">
                <Brand />
                <NavLinks reviewCount={reviewCount} onNavigate={() => setOpen(false)} />
                <SidebarNote />
              </div>
            </SheetContent>
          </Sheet>
          <div className="flex-1" />
          {me.data?.email ? <Avatar name={me.data.email} className="hidden sm:flex" /> : null}
          <span className="hidden text-sm text-muted-foreground sm:inline" data-testid="admin-email">
            {me.data?.email ?? ""}
          </span>
          <Button variant="outline" size="sm" onClick={logout}>
            <LogOut aria-hidden /> Log out
          </Button>
        </header>
        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  )
}
