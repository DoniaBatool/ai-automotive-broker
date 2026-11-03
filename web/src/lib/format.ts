import type { QuoteStatus, Stage } from "./types"

export const STAGE_LABEL: Record<Stage, string> = {
  NEW: "New",
  OUTREACH_SENT: "Outreach sent",
  COLLECTING: "Collecting replies",
  WINDOW_CLOSED: "Window closed",
  EVALUATING: "Evaluating",
  NEEDS_REVIEW: "Needs review",
  WINNER_SELECTED: "Winner selected",
  NOTIFIED: "Winner notified",
  NO_VALID_QUOTES: "No valid quotes",
  CANCELLED: "Cancelled",
  FAILED: "Failed",
}

export type Tone = "neutral" | "info" | "progress" | "attention" | "success" | "danger" | "muted"

export const STAGE_TONE: Record<Stage, Tone> = {
  NEW: "neutral",
  OUTREACH_SENT: "info",
  COLLECTING: "info",
  WINDOW_CLOSED: "progress",
  EVALUATING: "progress",
  NEEDS_REVIEW: "attention",
  WINNER_SELECTED: "success",
  NOTIFIED: "success",
  NO_VALID_QUOTES: "muted",
  CANCELLED: "muted",
  FAILED: "danger",
}

export const QUOTE_STATUS_LABEL: Record<QuoteStatus, string> = {
  EXTRACTED: "Extracted",
  VALIDATED: "Valid",
  INVALID: "Invalid",
  DUPLICATE: "Duplicate",
  NEEDS_REVIEW: "Needs review",
  WINNER: "Winner",
  NOT_WINNER: "Not winner",
  ERROR: "Error",
}

export const QUOTE_TONE: Record<QuoteStatus, Tone> = {
  EXTRACTED: "neutral",
  VALIDATED: "info",
  INVALID: "danger",
  DUPLICATE: "muted",
  NEEDS_REVIEW: "attention",
  WINNER: "success",
  NOT_WINNER: "muted",
  ERROR: "danger",
}

export const TONE_CLASS: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-800 border-slate-200",
  info: "bg-sky-50 text-sky-800 border-sky-200",
  progress: "bg-indigo-50 text-indigo-800 border-indigo-200",
  attention: "bg-amber-50 text-amber-900 border-amber-300",
  success: "bg-emerald-50 text-emerald-800 border-emerald-200",
  danger: "bg-red-50 text-red-800 border-red-200",
  muted: "bg-slate-50 text-slate-600 border-slate-200",
}

export function formatMoney(amount: number | null | undefined, currency?: string | null): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "—"
  if (currency && /^[A-Z]{3}$/.test(currency)) {
    try {
      return new Intl.NumberFormat("en-GB", { style: "currency", currency, maximumFractionDigits: 2 }).format(amount)
    } catch {
      /* unknown currency code: fall through */
    }
  }
  const n = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 }).format(amount)
  return currency ? `${n} ${currency}` : n
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return "—"
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d)
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—"
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
  if (Number.isNaN(d.getTime())) return "—"
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" }).format(d)
}

/** "in 3h 20m", "5m ago", "closed" — for the 24-hour window. */
export function formatCountdown(deadlineIso: string | null | undefined, now: Date = new Date()): string {
  if (!deadlineIso) return "—"
  const diff = new Date(deadlineIso).getTime() - now.getTime()
  const abs = Math.abs(diff)
  const h = Math.floor(abs / 3_600_000)
  const m = Math.floor((abs % 3_600_000) / 60_000)
  const span = h > 0 ? `${h}h ${m}m` : `${m}m`
  return diff >= 0 ? `closes in ${span}` : `closed ${span} ago`
}

export const CONDITION_LABEL = { new: "New", used: "Used", either: "New or used" } as const

export const ACTOR_LABEL = {
  system: "System",
  ai: "AI",
  admin: "Admin",
  customer: "Customer",
  dealer: "Dealer",
} as const

/** Human label for a timeline event type: QUOTE_NEEDS_REVIEW -> "Quote needs review". */
export function eventLabel(type: string): string {
  const s = type.toLowerCase().replace(/_/g, " ")
  return s.charAt(0).toUpperCase() + s.slice(1)
}
