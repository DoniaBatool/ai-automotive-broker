// Mirrors app/schemas/crm.py (FastAPI). Keep in sync when the API changes.

export type Stage =
  | "NEW"
  | "OUTREACH_SENT"
  | "COLLECTING"
  | "WINDOW_CLOSED"
  | "EVALUATING"
  | "NEEDS_REVIEW"
  | "WINNER_SELECTED"
  | "NOTIFIED"
  | "NO_VALID_QUOTES"
  | "CANCELLED"
  | "FAILED"

export type QuoteStatus =
  | "EXTRACTED"
  | "VALIDATED"
  | "INVALID"
  | "DUPLICATE"
  | "NEEDS_REVIEW"
  | "WINNER"
  | "NOT_WINNER"
  | "ERROR"

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface Admin {
  id: string
  email: string
  full_name: string
}

export interface RequestSummary {
  request_id: string
  contact_id: string
  customer_name: string
  vehicle: string
  status: Stage
  source: "intake_form" | "admin"
  created_at: string
  deadline: string | null
  reply_count: number
  best_price: number | null
  best_currency: string | null
  review_reason: string | null
}

export interface BoardColumn {
  key: string
  title: string
  stages: Stage[]
  count: number
  cards: RequestSummary[]
}

export interface OutboundEmail {
  id: string
  dealer_id: string | null
  kind: "OUTREACH" | "WINNER_NOTIFICATION"
  to_email: string
  subject: string
  body: string
  status: "QUEUED" | "SENT" | "FAILED"
  error: string | null
  sent_at: string | null
  created_at: string
}

export interface Reply {
  id: string
  dealer_id: string | null
  sender_email: string
  subject: string | null
  received_at: string
  clean_text: string
  had_pdf: boolean
  is_late: boolean
  status: string
  error: string | null
}

export interface Quote {
  id: number
  request_id: string
  reply_id: string | null
  dealer_id: string | null
  dealer_name: string
  dealer_email: string
  vehicle: string
  price: number | null
  currency: string | null
  normalized_price: number | null
  normalized_currency: string | null
  additional_fees: number | null
  delivery_time: string | null
  availability: string | null
  needs_review: boolean
  review_reason: string | null
  status: QuoteStatus
  invalid_reason: string | null
  review_state: "none" | "pending" | "approved" | "rejected"
  review_note: string | null
  received_at: string | null
}

export type RequestAction = "add_note" | "cancel" | "re_evaluate" | "pick_winner" | "close_no_winner"

export interface RequestDetail {
  request_id: string
  contact_id: string
  customer_name: string
  customer_email: string
  customer_phone: string | null
  vehicle: string
  vehicle_make: string
  vehicle_model: string
  vehicle_year: number
  trim: string | null
  vehicle_condition: "new" | "used" | "either"
  preferred_colour: string | null
  needed_by: string | null
  required_features: string | null
  budget: number | null
  budget_currency: string | null
  other_requirements: string | null
  source: "intake_form" | "admin"
  status: Stage
  review_reason: string | null
  created_at: string
  outreach_sent_at: string | null
  deadline: string | null
  closed_at: string | null
  winner_quote_id: number | null
  winner_dealer_id: string | null
  winner_dealer_email: string | null
  allowed_actions: RequestAction[]
  outbound_emails: OutboundEmail[]
  replies: Reply[]
  quotes: Quote[]
}

export interface TimelineEvent {
  id: number
  occurred_at: string
  event_type: string
  actor_type: "system" | "ai" | "admin" | "customer" | "dealer"
  actor_admin_id: string | null
  summary: string
  request_id: string | null
  contact_id: string | null
  dealer_id: string | null
  quote_id: number | null
  data: Record<string, unknown> | null
}

export interface Contact {
  id: string
  full_name: string
  email: string
  phone: string | null
  source: string
  notes: string | null
  created_at: string
  updated_at: string
  request_count: number
}

export interface Dealer {
  id: string
  name: string
  sales_email: string
  contact_name: string | null
  phone: string | null
  address: string | null
  status: "active" | "inactive"
  makes: string[] | null
  notes: string | null
  created_at: string
  updated_at: string
}

export interface DealerDetail {
  dealer: Dealer
  recent_quotes: Quote[]
  wins: number
  quote_count: number
}

export interface ContactDetail {
  contact: Contact
  requests: RequestSummary[]
}

export interface ReviewQuote extends Quote {
  request_vehicle: string
  reply_text: string | null
}

export interface ReviewQueue {
  requests: RequestSummary[]
  quotes: ReviewQuote[]
}

export interface Stats {
  by_stage: Record<Stage, number>
  open_requests: number
  needs_review: number
  pending_quote_reviews: number
  replies_last_24h: number
}

export interface IntakeInput {
  full_name: string
  email: string
  phone?: string | null
  vehicle_make: string
  vehicle_model: string
  vehicle_year: number
  trim?: string | null
  vehicle_condition: "new" | "used" | "either"
  preferred_colour?: string | null
  needed_by?: string | null
  required_features?: string | null
  budget?: number | null
  budget_currency?: string | null
  other_requirements?: string | null
  consent: boolean
  company_website?: string
  form_token?: string | null
}
