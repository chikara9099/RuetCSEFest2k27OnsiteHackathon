/**
 * A sample backend inside the browser, used until the real routes exist. It answers the routes in BACKEND_NEEDED.md.
 * Changes are kept in this browser's localStorage. Delete this folder when the real backend is ready.
 */
import { BANK_IDS, BANK_NAMES } from '@/lib/format'
import { CASES, CLOCK_START, DOCUMENTS, RUNS } from '@/lib/mock/records'
import { type Correction, viewCase, viewCases, viewFreezes } from '@/lib/mock/view'
import type { ActivityItem, BankId, BankRow, BankStatus, Correction as CorrectionRow, CostLine, Costs, Me, Notice, Overview } from '@/lib/types'

/** Accounts made in the sign-up form have no password here: we never store what somebody typed. */
type SampleUser = Omit<Me, 'bank_status'> & { password?: string }
type State = {
  users: SampleUser[]
  signedInAs: string | null
  banks: Record<BankId, BankStatus>
  notices: (Notice & { bank: BankId })[]
  corrections: Correction[]
  /** Ids of corrections that an admin told us not to learn from. */
  ignored: string[]
}

const STORE = 'golden-hour-sample'
const PASSWORD = 'sample-only'
const officer = (bank: BankId, email: string): SampleUser => ({
  id: `user-${bank}`,
  name: `${BANK_NAMES[bank]} officer`,
  email,
  role: 'OFFICER',
  bank,
  password: PASSWORD,
})

const FIRST_STATE: State = {
  users: [
    { id: 'user-admin', name: 'Golden Hour admin', email: 'admin@sample.test', role: 'ADMIN', bank: null, password: PASSWORD },
    officer('BCB', 'bcb@sample.test'),
    officer('NEON', 'neon@sample.test'),
    officer('DOEL', 'doel@sample.test'),
    officer('OHB', 'ohb@sample.test'),
  ],
  signedInAs: null,
  banks: { BCB: 'APPROVED', NEON: 'APPROVED', DOEL: 'WAITING', OHB: 'SUSPENDED', SKY: 'NOT_SIGNED_UP' },
  notices: [
    {
      id: 'notice-1',
      bank: 'BCB',
      title: 'Early closing on Thursday',
      body: 'On Thursday our branches close at 2 PM. Mobile banking works as usual.',
      created_at: '2026-12-31T18:00:00+06:00',
    },
    {
      id: 'notice-2',
      bank: 'NEON',
      title: 'New help desk hours',
      body: 'From Sunday, our help desk is open from 8 AM to 10 PM.',
      created_at: '2026-12-31T17:20:00+06:00',
    },
  ],
  corrections: [],
  ignored: [],
}

function load(): State {
  try {
    return { ...structuredClone(FIRST_STATE), ...JSON.parse(localStorage.getItem(STORE) ?? '{}') }
  } catch {
    return structuredClone(FIRST_STATE)
  }
}
const save = (state: State) => localStorage.setItem(STORE, JSON.stringify(state))

/** The sample clock runs at judging speed for six city minutes and then stands still, so the story stays the same. */
const openedAt = Date.now()
const cityNow = () =>
  new Date(Date.parse(CLOCK_START) + Math.min(6, (Date.now() - openedAt) / 9000) * 60_000).toISOString()

const json = (body: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const refuse = (status: number, detail: string) => json({ detail }, status)
const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`

function meOf(state: State): Me | null {
  const user = state.users.find((candidate) => candidate.id === state.signedInAs)
  if (!user) return null
  const { password: _password, ...visible } = user
  return { ...visible, bank_status: user.bank && state.banks[user.bank] }
}

// --- Signing in --------------------------------------------------------------------

type Body = Record<string, string>

function signIn(state: State, body: Body): Response {
  const user = state.users.find((candidate) => candidate.email === body.email.trim().toLowerCase())
  if (!user || (user.password && user.password !== body.password)) return refuse(401, 'The email or password is wrong.')
  state.signedInAs = user.id
  save(state)
  return json(meOf(state))
}

function signUp(state: State, body: Body): Response {
  const bank = body.bank as BankId
  const email = body.email.trim().toLowerCase()
  if (!BANK_IDS.includes(bank)) return refuse(422, 'Choose your bank.')
  if (state.banks[bank] !== 'NOT_SIGNED_UP') return refuse(409, `${BANK_NAMES[bank]} already has an account. Ask its officer.`)
  if (state.users.some((user) => user.email === email)) return refuse(409, 'This email already has an account.')
  const id = `user-${newId()}`
  state.users.push({ id, name: body.name.trim(), email, role: 'OFFICER', bank })
  state.banks[bank] = 'WAITING'
  state.signedInAs = id
  save(state)
  return json(meOf(state), 201)
}

function auth(action: string, state: State, body: Body): Response {
  if (action === 'sign-in') return signIn(state, body)
  if (action === 'sign-up') return signUp(state, body)
  if (action === 'sign-out') {
    state.signedInAs = null
    save(state)
    return json(null, 204)
  }
  const me = meOf(state)
  return me ? json(me) : refuse(401, 'Please sign in.')
}

// --- Admin -------------------------------------------------------------------------

const casesIn = (runId: string) => CASES.filter((raw) => raw.run_id === runId)

function activity(runId: string): ActivityItem[] {
  return casesIn(runId)
    .flatMap((raw) =>
      raw.steps.map((step, index) => ({
        id: `${raw.id}-${index}`,
        at: step.at,
        case_id: raw.id,
        city_case_id: raw.city_case_id,
        bank: step.bank,
        kind: step.kind,
        title: step.title,
        result: step.caller_words ? '' : step.result,
        failed: step.failed,
      })),
    )
    .sort((a, b) => b.at.localeCompare(a.at))
}

function overview(me: Me, runId: string): Overview {
  const rows = viewCases(me, runId, cityNow())
  const sum = (pick: (row: (typeof rows)[number]) => number) => rows.reduce((total, row) => total + pick(row), 0)
  return {
    open_cases: rows.filter((row) => row.status === 'OPEN').length,
    urgent_cases: rows.filter((row) => row.urgent.length > 0).length,
    unsure_cases: rows.filter((row) => row.unsure.length > 0).length,
    closed_cases: rows.filter((row) => row.status !== 'OPEN').length,
    money: {
      stolen: sum((row) => row.money.stolen),
      held: sum((row) => row.money.held),
      free: sum((row) => row.money.free),
      cashed: sum((row) => row.money.cashed),
      spent: sum((row) => row.money.spent),
    },
    llm_cost_usd: sum((row) => row.llm_cost_usd),
    failures: activity(runId).filter((item) => item.failed).length,
  }
}

function costs(runId: string): Costs {
  const raws = casesIn(runId)
  const calls = raws.flatMap((raw) => raw.calls)
  const total = (list: typeof calls) => list.reduce((sum, call) => sum + call.cost_usd, 0)
  const groupBy = (key: 'job' | 'model'): CostLine[] =>
    [...new Set(calls.map((call) => call[key]))]
      .map((name) => {
        const group = calls.filter((call) => call[key] === name)
        return { name, calls: group.length, cost_usd: total(group) }
      })
      .sort((a, b) => b.cost_usd - a.cost_usd)
  return {
    total_usd: total(calls),
    calls: calls.length,
    failed_calls: calls.filter((call) => call.failed).length,
    by_job: groupBy('job'),
    by_model: groupBy('model'),
    by_case: raws
      .map((raw) => ({
        case_id: raw.id,
        city_case_id: raw.city_case_id,
        summary: raw.summary,
        calls: raw.calls.length,
        cost_usd: total(raw.calls),
      }))
      .sort((a, b) => b.cost_usd - a.cost_usd),
  }
}

/** From an earlier run. Case K-3 used it. */
const OLD_CORRECTION: Omit<CorrectionRow, 'learning'> = {
  id: 'correction-old',
  bank: 'OHB',
  officer: 'Old Harbour Bank officer',
  at: '2026-12-31T15:10:00+06:00',
  verdict_was: 'hold',
  signs: ['unusual_sum', 'first_payment', 'story_fits'],
  reason: 'A single large payment was a land sale, not theft.',
}

function corrections(state: State): CorrectionRow[] {
  const decisions = CASES.flatMap((raw) => raw.decisions)
  const given = state.corrections.flatMap((item) => {
    const decision = decisions.find((candidate) => candidate.id === item.decision_id)
    if (!decision) return []
    const signs = decision.signals.map((sign) => sign.name)
    return [{ id: decision.id, bank: decision.bank, officer: item.by, at: item.at, verdict_was: decision.verdict, signs, reason: item.reason }]
  })
  return [...given.reverse(), OLD_CORRECTION].map((item) => ({ ...item, learning: !state.ignored.includes(item.id) }))
}

function banks(state: State, runId: string): BankRow[] {
  const connected = RUNS.find((run) => run.id === runId)?.connected_banks ?? []
  return BANK_IDS.map((id) => {
    const user = state.users.find((candidate) => candidate.bank === id)
    return {
      id,
      name: BANK_NAMES[id],
      status: state.banks[id],
      connected: connected.includes(id),
      officer: user ? { name: user.name, email: user.email } : null,
      cases: casesIn(runId).filter((raw) => [...raw.messages, ...raw.nodes, ...raw.freezes].some((item) => item.bank === id)).length,
      failures: activity(runId).filter((item) => item.failed && item.bank === id).length,
    }
  })
}

function admin(parts: string[], me: Me, state: State, runId: string, body: { learning?: boolean }): Response {
  if (me.role !== 'ADMIN') return refuse(403, 'Only an admin may see this.')
  const [page, bank, action] = parts
  if (page === 'corrections' && action) {
    state.ignored = state.ignored.filter((id) => id !== bank)
    if (!body.learning) state.ignored.push(bank)
    save(state)
    return json(null, 204)
  }
  if (page === 'corrections') return json(corrections(state))
  if (page === 'banks' && action) {
    if (state.banks[bank as BankId] === 'NOT_SIGNED_UP') return refuse(409, 'This bank has not signed up yet.')
    state.banks[bank as BankId] = action === 'approve' ? 'APPROVED' : 'SUSPENDED'
    save(state)
    return json(null, 204)
  }
  if (page === 'banks') return json(banks(state, runId))
  if (page === 'overview') return json(overview(me, runId))
  if (page === 'activity') return json(activity(runId))
  if (page === 'costs') return json(costs(runId))
  return refuse(404, 'Not found.')
}

// --- What both may open ---------------------------------------------------------------

function notices(method: string, id: string | undefined, me: Me, state: State, body: Body): Response {
  if (!me.bank) return refuse(403, 'Only a bank can write notices.')
  const own = state.notices.filter((notice) => notice.bank === me.bank)
  if (method === 'GET') return json(own.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)))
  const found = own.find((notice) => notice.id === id)
  if (method !== 'POST' && !found) return refuse(404, 'This notice no longer exists.')
  if (found) state.notices.splice(state.notices.indexOf(found), 1)
  if (method !== 'DELETE') {
    state.notices.push({
      id: newId(),
      bank: me.bank,
      title: body.title.trim(),
      body: body.body.trim(),
      created_at: new Date().toISOString(),
    })
  }
  save(state)
  return json(null, 204)
}

function documents(id: string | undefined, me: Me): Response {
  const visible = DOCUMENTS.filter((item) => me.role === 'ADMIN' || item.issuer === 'CITY' || item.issuer === me.bank)
  if (!id) return json(visible.map(({ text: _text, ...row }) => row))
  const found = visible.find((item) => item.id === id)
  return found ? json(found) : refuse(404, 'This document is not in your library.')
}

function correct(decisionId: string, me: Me, state: State, body: Body): Response {
  const decision = CASES.flatMap((raw) => raw.decisions).find((candidate) => candidate.id === decisionId)
  if (!decision || decision.bank !== me.bank) return refuse(404, 'This decision is not about your bank.')
  if (state.corrections.some((item) => item.decision_id === decisionId)) return refuse(409, 'This decision was already corrected.')
  state.corrections.push({ decision_id: decisionId, reason: body.reason.trim(), by: me.name, at: cityNow() })
  save(state)
  return json(null, 204)
}

function respond(path: string, init?: RequestInit): Response {
  const url = new URL(path, location.origin)
  const [page, id, ...rest] = url.pathname.replace('/api/', '').split('/').map(decodeURIComponent)
  const method = init?.method ?? 'GET'
  const body = (typeof init?.body === 'string' ? JSON.parse(init.body) : {}) as Body
  const runId = url.searchParams.get('run_id') ?? RUNS[0].id
  const state = load()

  if (page === 'auth') return auth(id, state, body)
  const me = meOf(state)
  if (!me) return refuse(401, 'Please sign in.')
  if (me.role !== 'ADMIN' && me.bank_status !== 'APPROVED') return refuse(403, 'Your bank has no access at the moment.')

  if (page === 'admin') return admin([id, ...rest], me, state, runId, body as { learning?: boolean })
  if (page === 'runs') return json(RUNS.map((run) => ({ ...run, city_now: run.status === 'ENDED' ? run.ends_at : cityNow() })))
  if (page === 'cases' && !id) return json(viewCases(me, runId, cityNow()))
  if (page === 'cases') {
    const found = viewCase(id, me, cityNow(), state.corrections)
    return found ? json(found) : refuse(404, 'This case does not exist, or it does not concern your bank.')
  }
  if (page === 'freezes') return json(viewFreezes(me, runId))
  if (page === 'documents') return documents(id, me)
  if (page === 'notices') return notices(method, id, me, state, body)
  if (page === 'decisions') return correct(id, me, state, body)
  return refuse(404, 'Not found.')
}

/** Waits a moment, as a real server would, so that loading states can be seen. */
export async function answer(path: string, init?: RequestInit): Promise<Response> {
  await new Promise((resolve) => setTimeout(resolve, 120))
  return respond(path, init)
}
