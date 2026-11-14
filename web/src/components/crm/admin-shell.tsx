"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Suspense, useEffect, useState } from "react"
import { Car, ClipboardCheck, KanbanSquare, List, LogOut, Menu, Store, Users } from "lucide-react"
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
      {NAV.map(({ href, label, icon: Icon, ...rest }) => {
        const active = pathname === href || pathname.startsWith(`${href}/`)
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-400",
              active ? "bg-sidebar-accent text-white" : "text-sidebar-muted hover:bg-sidebar-accent/60 hover:text-white",
            )}
          >
            <Icon className="size-4" aria-hidden />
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
    <Link href="/pipeline" className="flex items-center gap-2 px-3 text-white">
      <span className="flex size-8 items-center justify-center rounded-md bg-sky-600">
        <Car className="size-4" aria-hidden />
      </span>
      <span className="font-semibold">Automotive Broker</span>
    </Link>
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
    <div className="min-h-dvh lg:grid lg:grid-cols-[240px_1fr]">
      <aside className="hidden bg-sidebar py-5 lg:flex lg:flex-col lg:gap-6 lg:px-3">
        <Brand />
        <NavLinks reviewCount={reviewCount} />
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b bg-card/95 px-4 backdrop-blur lg:px-8">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 border-none bg-sidebar p-4">
              <SheetTitle className="sr-only">Menu</SheetTitle>
              <div className="flex flex-col gap-6 pt-2">
                <Brand />
                <NavLinks reviewCount={reviewCount} onNavigate={() => setOpen(false)} />
              </div>
            </SheetContent>
          </Sheet>
          <div className="flex-1" />
          <span className="hidden text-sm text-muted-foreground sm:inline" data-testid="admin-email">
            {me.data?.email ?? ""}
          </span>
          <Button variant="outline" size="sm" onClick={logout}>
            <LogOut aria-hidden /> Log out
          </Button>
        </header>
        <main className="flex-1 px-4 py-6 lg:px-8">{children}</main>
      </div>
    </div>
  )
}
