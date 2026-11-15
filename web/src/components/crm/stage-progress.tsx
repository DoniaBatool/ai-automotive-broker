import { Check } from "lucide-react"
import type { Stage } from "@/lib/types"
import { cn } from "@/lib/utils"

export const PROGRESS_STEPS = ["Request", "Outreach", "Replies", "Evaluation", "Winner"] as const

/** How far a request has travelled: index of the CURRENT step, or 5 when all are done. */
const STEP_INDEX: Record<Stage, number> = {
  NEW: 0,
  OUTREACH_SENT: 1,
  COLLECTING: 2,
  WINDOW_CLOSED: 3,
  EVALUATING: 3,
  NEEDS_REVIEW: 3,
  WINNER_SELECTED: 4,
  NOTIFIED: 5,
  NO_VALID_QUOTES: 3,
  CANCELLED: 0,
  FAILED: 0,
}

const STOPPED: ReadonlySet<Stage> = new Set(["NO_VALID_QUOTES", "CANCELLED", "FAILED"])

export function progressFor(stage: Stage): { current: number; stopped: boolean } {
  return { current: STEP_INDEX[stage] ?? 0, stopped: STOPPED.has(stage) }
}

/** Display only: the five steps of the pipeline with the current one highlighted. */
export function StageProgress({ stage }: { stage: Stage }) {
  const { current, stopped } = progressFor(stage)
  return (
    <ol className="flex items-start" aria-label="Request progress">
      {PROGRESS_STEPS.map((label, i) => {
        const done = !stopped && i < current
        const active = !stopped && i === current
        const attention = active && stage === "NEEDS_REVIEW"
        return (
          <li key={label} className="relative flex flex-1 flex-col items-center gap-1.5" aria-current={active ? "step" : undefined}>
            {i > 0 ? (
              <span
                aria-hidden
                className={cn("absolute top-3.5 right-1/2 h-0.5 w-full -translate-y-1/2", done || active ? "bg-indigo-500" : "bg-border")}
              />
            ) : null}
            <span
              className={cn(
                "relative z-10 flex size-7 items-center justify-center rounded-full text-xs font-semibold ring-4 ring-card",
                done && "bg-indigo-600 text-white",
                active && !attention && "border-2 border-indigo-600 bg-white text-indigo-700",
                attention && "bg-amber-400 text-amber-950",
                !done && !active && "bg-muted text-muted-foreground",
              )}
            >
              {done ? <Check className="size-3.5" aria-hidden /> : i + 1}
            </span>
            <span className={cn("text-center text-xs", done || active ? "font-medium text-foreground" : "text-muted-foreground")}>
              {label}
              {done ? <span className="sr-only"> (done)</span> : null}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
