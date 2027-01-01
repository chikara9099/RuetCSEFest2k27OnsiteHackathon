/**
 * Decides what each reader may see of a case. This is a working model of backend/app/portal/view_case.py.
 * The rules come from PLAN.md, section 10. Nothing that is hidden ever leaves this file.
 */
import { minutesUntil } from '@/lib/format'
import { CASES, type RawCase } from '@/lib/mock/records'
import type { BankId, CaseDetail, CaseRow, CaseViewer, Decision, Freeze, Me, Money } from '@/lib/types'

const URGENT_MINUTES = 8
const ACCOUNT_BANKS: Record<string, BankId> = { BC: 'BCB', DW: 'DOEL', NB: 'NEON', OH: 'OHB', SK: 'SKY' }

export type Correction = { decision_id: string; reason: string; by: string; at: string }

/** Null means the case does not concern this reader, and the route answers 404. */
function viewerOf(raw: RawCase, me: Me): CaseViewer | null {
  if (me.role === 'ADMIN') return 'admin'
  if (raw.messages.some((message) => message.bank === me.bank)) return 'caller_bank'
  const touched = [...raw.nodes, ...raw.freezes].some((item) => item.bank === me.bank)
  return touched ? 'path_bank' : null
}

/** Other banks' accounts keep only their last two digits, wherever they are written, free text included. */
function maskAccounts<T>(value: T, me: Me): T {
  if (me.role === 'ADMIN') return value
  const masked = JSON.stringify(value).replace(/\b(BC|DW|NB|OH|SK)-(\d+)\b/g, (whole, prefix: string, digits: string) =>
    ACCOUNT_BANKS[prefix] === me.bank ? whole : `••${digits.slice(-2)}`,
  )
  return JSON.parse(masked) as T
}

function moneyOf(raw: RawCase): Money {
  const sum = (state: string) =>
    raw.nodes.filter((node) => node.state === state).reduce((total, node) => total + node.stolen_amount, 0)
  return { stolen: sum('victim'), held: sum('held'), free: sum('free'), cashed: sum('cashed'), spent: sum('spent') }
}

/** A bank reads the reasons for its own accounts only. */
const decisionsFor = (raw: RawCase, me: Me) =>
  raw.decisions.filter((decision) => me.role === 'ADMIN' || decision.bank === me.bank)

function urgentReasons(raw: RawCase, now: string): string[] {
  if (raw.status !== 'OPEN') return []
  const ending = raw.freezes
    .filter((freeze) => freeze.status === 'ACTIVE' && freeze.lapses_at && minutesUntil(freeze.lapses_at, now) <= URGENT_MINUTES)
    .map((freeze) => `A temporary freeze of ${freeze.amount.toLocaleString('en-US')} Tk ends soon`)
  const free = moneyOf(raw).free
  return free > 0 ? [...ending, `${free.toLocaleString('en-US')} Tk of stolen money is not held`] : ending
}

const costOf = (raw: RawCase) => raw.calls.reduce((total, call) => total + call.cost_usd, 0)

function rowOf(raw: RawCase, me: Me, now: string): CaseRow {
  return maskAccounts(
    {
      id: raw.id,
      city_case_id: raw.city_case_id,
      status: raw.status,
      outcome: raw.outcome,
      opened_at: raw.opened_at,
      closed_at: raw.closed_at,
      summary: raw.summary,
      money: moneyOf(raw),
      urgent: urgentReasons(raw, now),
      unsure: decisionsFor(raw, me).flatMap((decision) => decision.unsure_about),
      llm_cost_usd: costOf(raw),
    },
    me,
  )
}

export function viewCases(me: Me, runId: string, now: string): CaseRow[] {
  return CASES.filter((raw) => raw.run_id === runId && viewerOf(raw, me)).map((raw) => rowOf(raw, me, now))
}

function freezesOf(raw: RawCase, me: Me): Freeze[] {
  return raw.freezes.map((freeze) =>
    maskAccounts({ ...freeze, id: `${raw.id}-${freeze.city_freeze_id}`, case_id: raw.id, city_case_id: raw.city_case_id }, me),
  )
}

/** The freezes page lists only freezes on the reader's own accounts. */
export function viewFreezes(me: Me, runId: string): Freeze[] {
  return CASES.filter((raw) => raw.run_id === runId)
    .flatMap((raw) => freezesOf(raw, me))
    .filter((freeze) => me.role === 'ADMIN' || freeze.bank === me.bank)
}

export function viewCase(id: string, me: Me, now: string, corrections: Correction[]): CaseDetail | null {
  const raw = CASES.find((candidate) => candidate.id === id)
  const viewer = raw && viewerOf(raw, me)
  if (!raw || !viewer) return null
  const knowsCaller = viewer === 'caller_bank'

  const decisions: Decision[] = decisionsFor(raw, me).map((decision) => {
    const found = corrections.find((correction) => correction.decision_id === decision.id)
    return {
      ...decision,
      correction: found ? { reason: found.reason, by: found.by, at: found.at } : null,
      can_correct: !found && decision.bank === me.bank,
    }
  })
  const nodeId = (account: string) => `${raw.id}-node-${raw.nodes.findIndex((node) => node.account === account)}`

  return {
    ...rowOf(raw, me, now),
    ...maskAccounts(
      {
        message_to_caller: knowsCaller ? raw.message_to_caller : null,
        report_to_bank: knowsCaller ? raw.report_to_bank : null,
        messages: raw.messages.filter((message) => message.bank === me.bank),
        decisions,
        money_map: {
          nodes: raw.nodes.map((node) => ({ ...node, id: nodeId(node.account) })),
          edges: raw.edges.map(({ from, to, ...edge }) => ({ ...edge, from_node: nodeId(from), to_node: nodeId(to) })),
        },
        steps: raw.steps.map(({ caller_words, bank: _bank, ...step }, index) => ({
          ...step,
          id: `${raw.id}-step-${index}`,
          result: caller_words && !knowsCaller ? '' : step.result,
          caller_words_hidden: caller_words && !knowsCaller,
        })),
        links: raw.links.map((link) => {
          const other = CASES.find((candidate) => candidate.id === link.case_id)
          const canOpen = other !== undefined && viewerOf(other, me) !== null
          return { ...link, city_case_id: canOpen ? other.city_case_id : null, can_open: canOpen }
        }),
      },
      me,
    ),
    viewer,
    city_now: now,
    freezes: freezesOf(raw, me),
  }
}
