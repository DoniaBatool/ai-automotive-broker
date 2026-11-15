import { Bot, Cog, Store, User, UserCog } from "lucide-react"
import { ACTOR_LABEL, eventLabel, formatDateTime } from "@/lib/format"
import type { TimelineEvent } from "@/lib/types"
import { cn } from "@/lib/utils"

const ICON = { system: Cog, ai: Bot, admin: UserCog, customer: User, dealer: Store } as const

// Who did it, at a glance: each actor has its own tint.
const ACTOR_TINT = {
  system: "bg-slate-100 text-slate-600 ring-slate-200",
  ai: "bg-violet-100 text-violet-700 ring-violet-200",
  admin: "bg-indigo-100 text-indigo-700 ring-indigo-200",
  customer: "bg-sky-100 text-sky-700 ring-sky-200",
  dealer: "bg-emerald-100 text-emerald-700 ring-emerald-200",
} as const

export function Timeline({ events }: { events: TimelineEvent[] }) {
  if (!events.length) return <p className="text-sm text-muted-foreground">No activity yet.</p>
  return (
    <ol className="relative mt-1 ml-5 space-y-5 border-l border-border pl-6" aria-label="Activity timeline">
      {events.map((e) => {
        const Icon = ICON[e.actor_type] ?? Cog
        return (
          <li key={e.id} className="relative">
            <span
              className={cn(
                "absolute top-0 -left-[38px] flex size-7 items-center justify-center rounded-full ring-4 ring-card",
                ACTOR_TINT[e.actor_type] ?? ACTOR_TINT.system,
              )}
            >
              <Icon className="size-3.5" aria-hidden />
            </span>
            <div className="flex flex-wrap items-baseline gap-x-2 text-xs text-muted-foreground">
              <span className="text-sm font-medium text-foreground">{eventLabel(e.event_type)}</span>
              <span>· {ACTOR_LABEL[e.actor_type] ?? e.actor_type}</span>
              <time dateTime={e.occurred_at}>· {formatDateTime(e.occurred_at)}</time>
            </div>
            <p className="mt-0.5 text-sm text-muted-foreground">{e.summary}</p>
          </li>
        )
      })}
    </ol>
  )
}
