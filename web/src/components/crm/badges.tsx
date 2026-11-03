import { cn } from "@/lib/utils"
import { QUOTE_STATUS_LABEL, QUOTE_TONE, STAGE_LABEL, STAGE_TONE, TONE_CLASS, type Tone } from "@/lib/format"
import type { QuoteStatus, Stage } from "@/lib/types"

export function ToneBadge({ tone, children, className }: { tone: Tone; children: React.ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        TONE_CLASS[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function StageBadge({ stage, className }: { stage: Stage; className?: string }) {
  return (
    <ToneBadge tone={STAGE_TONE[stage]} className={className}>
      {STAGE_LABEL[stage] ?? stage}
    </ToneBadge>
  )
}

export function QuoteStatusBadge({ status }: { status: QuoteStatus }) {
  return <ToneBadge tone={QUOTE_TONE[status]}>{QUOTE_STATUS_LABEL[status] ?? status}</ToneBadge>
}
