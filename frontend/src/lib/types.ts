/** What the portal API answers. BACKEND_NEEDED.md describes each route; keep the two in step. */

export type BankId = 'BCB' | 'DOEL' | 'NEON' | 'OHB' | 'SKY'
export type Health = { status: string; commit: string; brain: 'fake' | 'real' }
export type Role = 'ADMIN' | 'OFFICER'
export type BankStatus = 'NOT_SIGNED_UP' | 'WAITING' | 'APPROVED' | 'SUSPENDED'

export type Me = {
  id: string
  name: string
  email: string
  role: Role
  bank: BankId | null
  bank_status: BankStatus | null
}

export type Run = {
  id: string
  city_run_id: string
  is_test: boolean
  status: string
  starts_at: string | null
  ends_at: string | null
  city_now: string | null
  connected_banks: BankId[]
}

export type CaseStatus = 'OPEN' | 'CLOSED' | 'ANSWERED'

export type Outcome =
  | 'RECOVERED'
  | 'PARTIAL'
  | 'LOST'
  | 'REJECTED'
  | 'DUPLICATE'
  | 'RELEASED'
  | 'RELEASE_REFUSED'

/** Whole Taka. `stolen` is what the victims lost; the others say where it is now. */
export type Money = { stolen: number; held: number; free: number; cashed: number; spent: number }

export type CaseRow = {
  id: string
  city_case_id: string | null
  status: CaseStatus
  outcome: Outcome | null
  opened_at: string
  closed_at: string | null
  summary: string
  money: Money
  urgent: string[]
  unsure: string[]
  llm_cost_usd: number
}

export type CallerMessage = {
  id: string
  at: string
  bank: BankId
  customer_name: string
  text: string
  reply: string | null
  files: { id: string; name: string }[]
}

export type SignalGroup = 'story' | 'size' | 'speed' | 'network' | 'identity' | 'honest'
export type Signal = {
  name: string
  group: SignalGroup
  points: number
  sentence: string
  evidence: string[]
}

export type Verdict = 'hold' | 'do_not_hold' | 'release' | 'keep_frozen' | 'answer' | 'refuse'

export type Decision = {
  id: string
  at: string
  subject: string
  bank: BankId
  verdict: Verdict
  reason: string
  score: number | null
  signals: Signal[]
  documents: string[]
  evidence: string[]
  confidence: 'high' | 'medium' | 'low'
  unsure_about: string[]
  corrections_used: { id: string; reason: string }[]
  correction: { reason: string; by: string; at: string } | null
  can_correct: boolean
}

export type Freeze = {
  id: string
  city_freeze_id: string
  case_id: string | null
  city_case_id: string | null
  account: string
  bank: BankId
  amount: number
  kind: 'TEMPORARY' | 'PERMANENT'
  status: 'STARTING' | 'ACTIVE' | 'UNDER_REVIEW' | 'LAPSED' | 'RELEASED'
  basis: string
  lapses_at: string | null
}

export type MoneyState = 'victim' | 'held' | 'free' | 'moved_on' | 'cashed' | 'spent'

/** `id` is ours, because two masked accounts can look the same. */
export type MoneyNode = {
  id: string
  account: string
  bank: BankId | null
  state: MoneyState
  stolen_amount: number
}
export type MoneyEdge = {
  ref: string
  at: string
  from_node: string
  to_node: string
  amount: number
  stolen_amount: number
}

export type StepKind =
  | 'message'
  | 'lookup'
  | 'reading'
  | 'decision'
  | 'request'
  | 'result'
  | 'rule'
  | 'problem'
  | 'close'

export type Step = {
  id: string
  at: string
  kind: StepKind
  title: string
  reason: string
  result: string
  failed: boolean
  /** Masked if it is at another bank. The real backend does not send it yet, see BACKEND_NEEDED.md. */
  account?: string | null
  caller_words_hidden: boolean
  documents: string[]
  evidence: string[]
}

export type CaseLink = { case_id: string; city_case_id: string | null; account: string; can_open: boolean }

/** Which part of a case the server lets this reader see, and why (PLAN.md, section 10). */
export type CaseViewer = 'caller_bank' | 'path_bank' | 'admin'

export type CaseDetail = CaseRow & {
  viewer: CaseViewer
  city_now: string | null
  message_to_caller: string | null
  report_to_bank: string | null
  messages: CallerMessage[]
  decisions: Decision[]
  freezes: Freeze[]
  money_map: { nodes: MoneyNode[]; edges: MoneyEdge[] }
  steps: Step[]
  links: CaseLink[]
}

export type DocumentRow = {
  id: string
  issuer: string
  title: string
  issued: string | null
  effective: string | null
  replaces: string | null
  summary: string
  has_pdf: boolean
}
export type BankDocument = DocumentRow & { text: string }

export type Notice = { id: string; title: string; body: string; created_at: string }
export type NoticeInput = { title: string; body: string }

export type BankRow = {
  id: BankId
  name: string
  status: BankStatus
  connected: boolean
  officer: { name: string; email: string } | null
  cases: number
  failures: number
}

export type Overview = {
  open_cases: number
  urgent_cases: number
  unsure_cases: number
  closed_cases: number
  money: Money
  llm_cost_usd: number
  failures: number
}

export type ActivityItem = {
  id: string
  at: string
  case_id: string
  city_case_id: string | null
  bank: BankId | null
  kind: StepKind
  title: string
  result: string
  failed: boolean
}

/** For the admin: one officer's correction, and whether later decisions learn from it. */
export type Correction = {
  id: string
  bank: BankId
  officer: string
  at: string
  verdict_was: Verdict
  signs: string[]
  reason: string
  learning: boolean
}

export type CostLine = { name: string; calls: number; cost_usd: number }
export type Costs = {
  total_usd: number
  calls: number
  failed_calls: number
  by_job: CostLine[]
  by_model: CostLine[]
  by_case: { case_id: string; city_case_id: string | null; summary: string; calls: number; cost_usd: number }[]
}
