import type { BankStatus, CaseViewer, Decision, Freeze, MoneyState, Outcome, SignalGroup, StepKind, Verdict } from '@/lib/types'

export type Tone = 'good' | 'warn' | 'bad' | 'info' | 'plain'
type Label = { text: string; tone: Tone }

export const OUTCOMES: Record<Outcome, Label> = {
  RECOVERED: { text: 'Recovered', tone: 'good' },
  PARTIAL: { text: 'Partly recovered', tone: 'warn' },
  LOST: { text: 'Lost', tone: 'bad' },
  REJECTED: { text: 'Rejected, not theft', tone: 'plain' },
  DUPLICATE: { text: 'Duplicate', tone: 'plain' },
  RELEASED: { text: 'Money released', tone: 'good' },
  RELEASE_REFUSED: { text: 'Release refused', tone: 'plain' },
}

export const VERDICTS: Record<Verdict, Label> = {
  hold: { text: 'Hold the money', tone: 'good' },
  do_not_hold: { text: 'Do not hold', tone: 'plain' },
  release: { text: 'Release the money', tone: 'good' },
  keep_frozen: { text: 'Keep it frozen', tone: 'warn' },
  answer: { text: 'Answer the message', tone: 'info' },
  refuse: { text: 'Refuse the request', tone: 'plain' },
}

export const BANK_STATUSES: Record<BankStatus, Label> = {
  NOT_SIGNED_UP: { text: 'Not signed up', tone: 'plain' },
  WAITING: { text: 'Waiting for approval', tone: 'warn' },
  APPROVED: { text: 'Approved', tone: 'good' },
  SUSPENDED: { text: 'Suspended', tone: 'bad' },
}

export const FREEZE_STATUSES: Record<Freeze['status'], Label> = {
  STARTING: { text: 'Starting', tone: 'info' },
  ACTIVE: { text: 'Active', tone: 'good' },
  UNDER_REVIEW: { text: 'Under review', tone: 'warn' },
  LAPSED: { text: 'Ended', tone: 'bad' },
  RELEASED: { text: 'Released', tone: 'plain' },
}

export const MONEY_STATES: Record<MoneyState, string> = {
  victim: 'Taken from here',
  held: 'Held',
  free: 'Not held yet',
  moved_on: 'Passed on',
  cashed: 'Taken as cash',
  spent: 'Paid to a shop',
}

export const SIGNAL_GROUPS: Record<SignalGroup, string> = {
  story: 'Story',
  size: 'Size',
  speed: 'Speed',
  network: 'Network',
  identity: 'Identity',
  honest: 'Honest history',
}

export const STEP_KINDS: Record<StepKind, string> = {
  message: 'Message',
  lookup: 'Look-up',
  reading: 'Reading',
  decision: 'Decision',
  request: 'Request',
  result: 'Result',
  rule: 'Bank rule',
  problem: 'Problem',
  close: 'Closed',
}

export const VIEWER_NOTES: Record<CaseViewer, string> = {
  caller_bank: 'Your customer wrote to us. Accounts at other banks show only their last two digits.',
  path_bank:
    'The money touched an account at your bank. You see the trail and the reasons for your own accounts. The caller’s name, words and files stay with their bank.',
  admin: 'You see how the service handled the case. The caller’s name, words and files stay with their bank.',
}

const isAccount = (subject: string) => /^(BC|DW|NB|OH|SK)-/.test(subject)

/** The Brain names a sign like `first_payment`. */
export const signName = (name: string) => name.replaceAll('_', ' ')

/** The Brain learns only from decisions to hold or not to hold an account (backend/app/brain/corrections.py). */
export const teachesLaterCases = ({ verdict, subject }: Pick<Decision, 'verdict' | 'subject'>) =>
  isAccount(subject) && (verdict === 'hold' || verdict === 'do_not_hold')

/** A decision is about an account, about a freeze that somebody wants to end, or about the message itself. */
export function decisionTitle({ verdict, subject }: Pick<Decision, 'verdict' | 'subject'>): string {
  const { text } = VERDICTS[verdict]
  if (isAccount(subject)) return `${text}: ${subject}`
  if (subject.startsWith('FZ-')) return `${text}: freeze ${subject}`
  return `The caller’s message: ${text.toLowerCase()}`
}

const LLM_JOBS: Record<string, string> = {
  read_message: 'Reading messages',
  read_file: 'Reading files',
  judge: 'Judging close calls',
  write_lesson: 'Learning from corrections',
  pick_documents: 'Finding the right documents',
  answer_question: 'Answering questions',
  extract_rule: 'Reading new rules',
}
export const jobName = (job: string) => LLM_JOBS[job] ?? job
