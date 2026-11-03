import { Bot, Cog, Store, User, UserCog } from "lucide-react"
import { ACTOR_LABEL, eventLabel, formatDateTime } from "@/lib/format"
import type { TimelineEvent } from "@/lib/types"

const ICON = { system: Cog, ai: Bot, admin: UserCog, customer: User, dealer: Store } as const

export function Timeline({ events }: { events: TimelineEvent[] }) {
  if (!events.length) return <p className="text-sm text-muted-foreground">No activity yet.</p>
  return (
    <ol className="relative space-y-4 border-l border-border pl-5" aria-label="Activity timeline">
      {events.map((e) => {
        const Icon = ICON[e.actor_type] ?? Cog
        return (
          <li key={e.id} className="relative">
            <span className="absolute -left-[29px] flex size-6 items-center justify-center rounded-full border bg-card text-muted-foreground">
              <Icon className="size-3.5" aria-hidden />
            </span>
            <div className="flex flex-wrap items-baseline gap-x-2 text-xs text-muted-foreground">
              <span className="font-medium text-foreground">{eventLabel(e.event_type)}</span>
              <span>· {ACTOR_LABEL[e.actor_type] ?? e.actor_type}</span>
              <time dateTime={e.occurred_at}>· {formatDateTime(e.occurred_at)}</time>
            </div>
            <p className="mt-0.5 text-sm">{e.summary}</p>
          </li>
        )
      })}
    </ol>
  )
}
