import { cn } from "@/lib/utils"
import { QUOTE_STATUS_LABEL, QUOTE_TONE, STAGE_LABEL, STAGE_TONE, TONE_CLASS, type Tone } from "@/lib/format"
import type { QuoteStatus, Stage } from "@/lib/types"

const DOT: Record<Tone, string> = {
  neutral: "bg-slate-400",
  info: "bg-sky-500",
  progress: "bg-indigo-500",
  attention: "bg-amber-500",
  success: "bg-emerald-500",
  danger: "bg-red-500",
  muted: "bg-slate-300",
}

export function ToneBadge({ tone, children, className, dot = false }: {
  tone: Tone; children: React.ReactNode; className?: string; dot?: boolean
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
        TONE_CLASS[tone],
        className,
      )}
    >
      {dot ? <span className={cn("size-1.5 rounded-full", DOT[tone])} aria-hidden /> : null}
      {children}
    </span>
  )
}

export function StageBadge({ stage, className }: { stage: Stage; className?: string }) {
  return (
    <ToneBadge tone={STAGE_TONE[stage]} className={className} dot>
      {STAGE_LABEL[stage] ?? stage}
    </ToneBadge>
  )
}

export function QuoteStatusBadge({ status }: { status: QuoteStatus }) {
  return <ToneBadge tone={QUOTE_TONE[status]} dot>{QUOTE_STATUS_LABEL[status] ?? status}</ToneBadge>
}
