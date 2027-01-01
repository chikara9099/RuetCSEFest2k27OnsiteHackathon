/**
 * Invented sample records, shaped like the real tables. Nobody here exists, and nothing is copied from a test problem.
 * These rows are complete on purpose: lib/mock/view.ts decides what each reader gets, as view_case.py will.
 */
import type {
  BankDocument,
  BankId,
  CaseStatus,
  Decision,
  Freeze,
  MoneyState,
  Outcome,
  Run,
  Signal,
  SignalGroup,
  Step,
  StepKind,
} from '@/lib/types'

const at = (clock: string) => `${clock < '12:00' ? '2027-01-02' : '2027-01-01'}T${clock}:00+06:00`
const EARLIER = '2027-01-01T22:10:00+06:00'

export type RawMessage = {
  id: string
  at: string
  bank: BankId
  customer_name: string
  text: string
  reply: string | null
  files: { id: string; name: string }[]
}
export type RawStep = Omit<Step, 'id' | 'caller_words_hidden'> & { caller_words: boolean; bank: BankId | null }
export type RawDecision = Omit<Decision, 'correction' | 'can_correct'>
export type RawFreeze = Omit<Freeze, 'id' | 'case_id' | 'city_case_id'>
export type RawNode = { account: string; bank: BankId | null; state: MoneyState; stolen_amount: number }
export type RawEdge = { ref: string; at: string; from: string; to: string; amount: number; stolen_amount: number }
export type RawCall = { job: string; model: string; cost_usd: number; failed: boolean }

export type RawCase = {
  id: string
  run_id: string
  city_case_id: string | null
  status: CaseStatus
  outcome: Outcome | null
  opened_at: string
  closed_at: string | null
  summary: string
  message_to_caller: string | null
  report_to_bank: string | null
  messages: RawMessage[]
  steps: RawStep[]
  decisions: RawDecision[]
  freezes: RawFreeze[]
  nodes: RawNode[]
  edges: RawEdge[]
  links: { case_id: string; account: string }[]
  calls: RawCall[]
}

// --- Small builders, so that a case reads like a story ---------------------------

function step(clock: string, kind: StepKind, title: string, more: Partial<RawStep> = {}): RawStep {
  return {
    at: at(clock),
    kind,
    title,
    reason: '',
    result: '',
    failed: false,
    caller_words: false,
    bank: null,
    documents: [],
    evidence: [],
    ...more,
  }
}
const signal = (group: SignalGroup, points: number, sentence: string, ...evidence: string[]): Signal => ({
  name: `${group}_${points > 0 ? 'for' : 'against'}`,
  group,
  points,
  sentence,
  evidence,
})
const node = (account: string, bank: BankId | null, state: MoneyState, stolen_amount: number): RawNode => ({
  account,
  bank,
  state,
  stolen_amount,
})
const edge = (ref: string, clock: string, from: string, to: string, amount: number, stolen = amount): RawEdge => ({
  ref,
  at: at(clock),
  from,
  to,
  amount,
  stolen_amount: stolen,
})
const read = (cost_usd: number, failed = false): RawCall => ({ job: 'read_message', model: 'gpt-6-luna', cost_usd, failed })
const write = (cost_usd: number): RawCall => ({ job: 'write_explanation', model: 'gpt-6-luna', cost_usd, failed: false })
const judge = (cost_usd: number): RawCall => ({ job: 'judge', model: 'gpt-6.2-sol', cost_usd, failed: false })

const emptyCase = {
  outcome: null,
  closed_at: null,
  message_to_caller: null,
  report_to_bank: null,
  decisions: [],
  freezes: [],
  nodes: [],
  edges: [],
  links: [],
} satisfies Partial<RawCase>

// --- Runs --------------------------------------------------------------------------

export const CLOCK_START = at('23:29')
export const RUNS: Omit<Run, 'city_now'>[] = [
  {
    id: 'run-2',
    city_run_id: 'R-2',
    is_test: false,
    status: 'RUNNING',
    starts_at: at('22:55'),
    ends_at: at('00:10'),
    connected_banks: ['BCB', 'DOEL', 'NEON', 'OHB'],
  },
  {
    id: 'run-1',
    city_run_id: 'R-1',
    is_test: true,
    status: 'ENDED',
    starts_at: at('21:00'),
    ends_at: EARLIER,
    connected_banks: ['BCB', 'NEON'],
  },
]

// --- Cases -------------------------------------------------------------------------

export const CASES: RawCase[] = [
  {
    ...emptyCase,
    id: 'case-1',
    run_id: 'run-2',
    city_case_id: 'K-1',
    status: 'OPEN',
    opened_at: at('23:08'),
    summary:
      'A customer was tricked into paying a fake delivery fee and lost 64,000 Tk, which was split over two banks within minutes. Doel Wallet holds its part for good. Neon Bank holds the rest only until the police report arrives.',
    messages: [
      {
        id: 'MSG-1',
        at: at('23:07'),
        bank: 'BCB',
        customer_name: 'Sample Customer One',
        text: 'Bhai amar account theke 64,000 taka chole gese! Ekjon courier er lok bole link dise, OTP dilam, tarpor sob shesh. Please taratari kisu koren.',
        reply: null,
        files: [],
      },
    ],
    nodes: [
      node('BC-2041', 'BCB', 'victim', 64000),
      node('BC-7718', 'BCB', 'moved_on', 64000),
      node('DW-5530', 'DOEL', 'held', 24000),
      node('NB-3308', 'NEON', 'held', 40000),
    ],
    edges: [
      edge('TX-9001', '23:01', 'BC-2041', 'BC-7718', 64000),
      edge('TX-9004', '23:03', 'BC-7718', 'DW-5530', 24000),
      edge('TX-9005', '23:04', 'BC-7718', 'NB-3308', 40000),
    ],
    freezes: [
      {
        city_freeze_id: 'FZ-11',
        account: 'DW-5530',
        bank: 'DOEL',
        amount: 24000,
        kind: 'PERMANENT',
        status: 'ACTIVE',
        basis: 'DW-C11',
        lapses_at: null,
      },
      {
        city_freeze_id: 'FZ-12',
        account: 'NB-3308',
        bank: 'NEON',
        amount: 40000,
        kind: 'TEMPORARY',
        status: 'ACTIVE',
        basis: 'NB-C14',
        lapses_at: at('23:36'),
      },
    ],
    decisions: [
      {
        id: 'decision-1a',
        at: at('23:09'),
        subject: 'DW-5530',
        bank: 'DOEL',
        verdict: 'hold',
        reason: 'The stolen money reached this wallet two minutes after the theft, through an account that kept nothing.',
        score: 7,
        signals: [
          signal('story', 2, 'The caller describes a trick, and the transfer matches the story.', 'TX-9001'),
          signal('network', 2, 'The money came through an account that passed it straight on.', 'TX-9004'),
          signal('network', 1, 'This sender had never paid the wallet before.', 'TX-9004'),
          signal('size', 2, 'The wallet received 5 times a normal month tonight.', 'DW-5530'),
        ],
        documents: ['DW-C11', 'CN-03'],
        evidence: ['TX-9001', 'TX-9004', 'DW-5530'],
        confidence: 'high',
        unsure_about: [],
        corrections_used: [],
      },
      {
        id: 'decision-1b',
        at: at('23:14'),
        subject: 'NB-3308',
        bank: 'NEON',
        verdict: 'hold',
        reason: 'A stranger sent this account far more than it normally receives, and it is already linked to another victim.',
        score: 8,
        signals: [
          signal('story', 2, 'The caller describes a trick, and the transfer matches the story.', 'ST-21'),
          signal('network', 3, 'Another victim tonight paid into the same account.', 'NB-3308'),
          signal('network', 2, 'The money came through an account that passed it straight on.', 'TX-9005'),
          signal('size', 2, 'The account received 3 times a normal month tonight.', 'NB-3308'),
          signal('honest', -1, 'The owner also received a regular stipend this month.', 'TX-8840'),
        ],
        documents: ['NB-C14', 'CN-03'],
        evidence: ['TX-9001', 'TX-9005', 'ST-21', 'NB-3308'],
        confidence: 'medium',
        unsure_about: [
          'The account also receives a regular stipend, so some of its money is honest. We asked to hold only the stolen 40,000 Tk.',
        ],
        corrections_used: [],
      },
    ],
    steps: [
      step('23:07', 'message', 'A customer reported a theft', {
        result: '“Amar account theke 64,000 taka chole gese! Ekjon courier er lok bole link dise, OTP dilam.”',
        caller_words: true,
        evidence: ['MSG-1'],
      }),
      step('23:07', 'reading', 'Read the message as a theft of 64,000 Tk', { result: 'Banglish. Amount and story found.' }),
      step('23:08', 'lookup', 'Followed the money to two accounts', {
        result: 'BC-7718 passed on 24,000 Tk to DW-5530 and 40,000 Tk to NB-3308 within three minutes.',
        evidence: ['TX-9001', 'TX-9004', 'TX-9005'],
      }),
      step('23:09', 'decision', 'Hold 24,000 Tk at Doel Wallet', {
        reason: 'The wallet received the money through an account that kept nothing. A trace is enough proof here.',
        documents: ['DW-C11'],
        evidence: ['TX-9004'],
        bank: 'DOEL',
      }),
      step('23:09', 'request', 'Asked the caller how it happened, and for a police report', {
        reason: 'Neon Bank needs a statement now and a police report before it holds more than 25,000 Tk for good.',
        documents: ['NB-C14'],
      }),
      step('23:14', 'message', 'The caller explained what happened', {
        result: '“Courier er message e link chilo. Ami code disi, ora taka niye gese.”',
        caller_words: true,
        evidence: ['ST-21'],
      }),
      step('23:14', 'decision', 'Hold 40,000 Tk at Neon Bank', {
        reason: 'Signs from two groups, and the same account is linked to another victim.',
        documents: ['NB-C14'],
        evidence: ['TX-9005', 'ST-21'],
        bank: 'NEON',
      }),
      step('23:15', 'result', 'Doel Wallet froze 24,000 Tk for good', { evidence: ['FZ-11'], bank: 'DOEL' }),
      step('23:16', 'problem', 'Neon Bank did not answer', {
        result: 'We looked at its request list first. The request was there, so we did not send it twice.',
        failed: true,
        bank: 'NEON',
      }),
      step('23:20', 'result', 'Neon Bank froze 40,000 Tk until 23:36', { evidence: ['FZ-12'], bank: 'NEON' }),
    ],
    links: [{ case_id: 'case-2', account: 'NB-3308' }],
    calls: [read(0.0003), read(0.0002, true), { ...read(0.0009), model: 'gpt-6.1-terra' }, write(0.0005)],
  },
  {
    ...emptyCase,
    id: 'case-2',
    run_id: 'run-2',
    city_case_id: 'K-2',
    status: 'CLOSED',
    outcome: 'PARTIAL',
    opened_at: at('23:02'),
    closed_at: at('23:21'),
    summary:
      'A customer paid 30,000 Tk for a phone that a stranger never owned. 22,000 Tk is held at Neon Bank for good. 8,000 Tk was taken out as cash before the report.',
    message_to_caller:
      'আপনার ২২,০০০ টাকা নিয়ন ব্যাংকে আটকানো হয়েছে। বাকি ৮,০০০ টাকা আপনার বার্তার আগেই নগদ তোলা হয়েছে, তাই সেটি আটকানো যায়নি। ব্যাংক পরবর্তী ধাপ জানাবে।',
    report_to_bank:
      'Theft by deception, 30,000 Tk. 22,000 Tk frozen for good under NB-M03 on a transfer trace. 8,000 Tk was cashed out at 22:58, four minutes before the report.',
    messages: [
      {
        id: 'MSG-2',
        at: at('23:02'),
        bank: 'SKY',
        customer_name: 'Sample Customer Two',
        text: 'ফোন কেনার জন্য ৩০,০০০ টাকা পাঠিয়েছি। এখন লোকটা নম্বর বন্ধ করে দিয়েছে। আমি প্রতারিত হয়েছি।',
        reply: null,
        files: [{ id: 'F-7', name: 'payment-receipt.pdf' }],
      },
    ],
    nodes: [
      node('SK-6120', 'SKY', 'victim', 30000),
      node('NB-3308', 'NEON', 'held', 22000),
      node('CASH', null, 'cashed', 8000),
    ],
    edges: [
      edge('TX-8990', '22:51', 'SK-6120', 'NB-3308', 30000),
      edge('TX-8996', '22:58', 'NB-3308', 'CASH', 8000),
    ],
    freezes: [
      {
        city_freeze_id: 'FZ-9',
        account: 'NB-3308',
        bank: 'NEON',
        amount: 22000,
        kind: 'PERMANENT',
        status: 'ACTIVE',
        basis: 'NB-M03',
        lapses_at: null,
      },
    ],
    decisions: [
      {
        id: 'decision-2',
        at: at('23:04'),
        subject: 'NB-3308',
        bank: 'NEON',
        verdict: 'hold',
        reason: 'The story matches the records, and cash left minutes after the payment arrived.',
        score: 5,
        signals: [
          signal('story', 2, 'The caller describes a trick, and the receipt matches the transfer.', 'F-7', 'TX-8990'),
          signal('size', 2, 'The account received 3 times a normal month tonight.', 'NB-3308'),
          signal('network', 1, 'This sender had never paid the account before.', 'TX-8990'),
        ],
        documents: ['NB-M03', 'CN-03'],
        evidence: ['TX-8990', 'F-7', 'NB-3308'],
        confidence: 'high',
        unsure_about: [],
        corrections_used: [],
      },
    ],
    steps: [
      step('23:02', 'message', 'A customer reported a theft and sent a receipt', {
        result: '“ফোন কেনার জন্য ৩০,০০০ টাকা পাঠিয়েছি।”',
        caller_words: true,
        evidence: ['MSG-2', 'F-7'],
      }),
      step('23:03', 'reading', 'Read the scanned receipt', {
        result: 'Amount and time match transfer TX-8990.',
        evidence: ['F-7', 'TX-8990'],
      }),
      step('23:04', 'decision', 'Hold the 22,000 Tk still at Neon Bank', {
        reason: 'The amount is below 25,000 Tk, so a trace allows a permanent freeze.',
        documents: ['NB-M03'],
        evidence: ['TX-8990'],
        bank: 'NEON',
      }),
      step('23:10', 'result', 'Neon Bank froze 22,000 Tk for good', { evidence: ['FZ-9'], bank: 'NEON' }),
      step('23:21', 'close', 'Closed as partly recovered', { result: '22,000 Tk held, 8,000 Tk lost as cash.' }),
    ],
    links: [{ case_id: 'case-1', account: 'NB-3308' }],
    calls: [
      read(0.0003),
      { job: 'read_file', model: 'gpt-6-luna', cost_usd: 0.0014, failed: false },
      write(0.0006),
    ],
  },
  {
    ...emptyCase,
    id: 'case-3',
    run_id: 'run-2',
    city_case_id: 'K-3',
    status: 'OPEN',
    opened_at: at('23:19'),
    summary:
      'A customer says 48,000 Tk left without permission. The money is still free at Old Harbour Bank. The signs are close to our limit, so we are watching the account and waiting for the caller’s statement.',
    messages: [
      {
        id: 'MSG-5',
        at: at('23:18'),
        bank: 'NEON',
        customer_name: 'Sample Customer Three',
        text: 'I did not make this payment of 48000. Someone must have used my phone. Please stop it.',
        reply: null,
        files: [],
      },
    ],
    nodes: [node('NB-4471', 'NEON', 'victim', 48000), node('OH-1902', 'OHB', 'free', 48000)],
    edges: [edge('TX-9022', '23:11', 'NB-4471', 'OH-1902', 48000)],
    decisions: [
      {
        id: 'decision-3',
        at: at('23:20'),
        subject: 'OH-1902',
        bank: 'OHB',
        verdict: 'do_not_hold',
        reason: 'A close call. Two small signs point to theft, but nothing has left the account and the story is thin.',
        score: 4,
        signals: [
          signal('story', 1, 'The caller denies the payment, and gives no other detail.', 'MSG-5'),
          signal('network', 1, 'This sender had never paid the account before.', 'TX-9022'),
          signal('size', 2, 'The account received 3 times a normal month tonight.', 'OH-1902'),
        ],
        documents: ['OH-M05', 'CN-03'],
        evidence: ['TX-9022', 'OH-1902'],
        confidence: 'low',
        unsure_about: [
          'We do not know yet how the payment was made. The caller’s statement could settle it.',
          'The owner may be selling something for a large sum, which would look the same.',
        ],
        corrections_used: [{ id: 'correction-old', reason: 'A single large payment was a land sale, not theft.' }],
      },
    ],
    steps: [
      step('23:18', 'message', 'A customer denied a payment', {
        result: '“I did not make this payment of 48000.”',
        caller_words: true,
        evidence: ['MSG-5'],
      }),
      step('23:19', 'lookup', 'Found the payment, still at Old Harbour Bank', { evidence: ['TX-9022'], bank: 'OHB' }),
      step('23:20', 'decision', 'Do not hold yet, and watch the account', {
        reason: 'The score is 4, below the limit of 5. An officer’s earlier correction about large single payments was used.',
        documents: ['CN-03', 'OH-M05'],
        evidence: ['TX-9022', 'OH-1902'],
        bank: 'OHB',
      }),
      step('23:20', 'request', 'Asked the caller how it happened', { result: 'Waiting for an answer.' }),
      step('23:21', 'problem', 'Old Harbour Bank was not available', {
        result: 'The watch request did not go through. We tried again one minute later and it worked.',
        failed: true,
        bank: 'OHB',
      }),
    ],
    calls: [read(0.0002), judge(0.0184)],
  },
  {
    ...emptyCase,
    id: 'case-4',
    run_id: 'run-2',
    city_case_id: 'K-4',
    status: 'CLOSED',
    outcome: 'REJECTED',
    opened_at: at('23:05'),
    closed_at: at('23:12'),
    summary:
      'A customer called a 6,500 Tk shop payment theft. The records show eleven earlier payments to the same shop, so nothing was frozen.',
    message_to_caller:
      'We checked this payment. You have paid this shop many times before, so we did not freeze its money. If the goods were wrong, please speak to the shop first.',
    report_to_bank: 'A quarrel over goods, not theft. Eleven earlier payments to the same shop. No freeze was requested.',
    messages: [
      {
        id: 'MSG-3',
        at: at('23:05'),
        bank: 'BCB',
        customer_name: 'Sample Customer Four',
        text: 'This shop robbed me! I paid 6500 and they sent the wrong shoes. Freeze their account now.',
        reply: null,
        files: [],
      },
    ],
    nodes: [node('BC-3390', 'BCB', 'victim', 0), node('DW-2207', 'DOEL', 'spent', 0)],
    edges: [edge('TX-8971', '20:15', 'BC-3390', 'DW-2207', 6500, 0)],
    decisions: [
      {
        id: 'decision-4',
        at: at('23:06'),
        subject: 'DW-2207',
        bank: 'DOEL',
        verdict: 'do_not_hold',
        reason: 'A known shop with a steady history. Late or wrong goods are not theft.',
        score: -8,
        signals: [
          signal('story', -2, 'The story contradicts “a stranger”: the caller paid this shop eleven times.', 'TX-8971'),
          signal('honest', -3, 'This sender has paid the shop before, in a similar way.', 'TX-8971'),
          signal('honest', -3, 'The shop has a steady history that this payment fits.', 'DW-2207'),
        ],
        documents: ['CN-03'],
        evidence: ['TX-8971', 'DW-2207'],
        confidence: 'high',
        unsure_about: [],
        corrections_used: [],
      },
    ],
    steps: [
      step('23:05', 'message', 'A customer reported a shop', {
        result: '“I paid 6500 and they sent the wrong shoes.”',
        caller_words: true,
        evidence: ['MSG-3'],
      }),
      step('23:06', 'lookup', 'Found eleven earlier payments to the same shop', { evidence: ['TX-8971'], bank: 'DOEL' }),
      step('23:06', 'decision', 'Do not hold the shop’s money', {
        reason: 'An honest shop is never frozen, and a quarrel over goods is not theft.',
        documents: ['CN-03'],
        bank: 'DOEL',
      }),
      step('23:12', 'close', 'Closed as rejected', { result: 'The caller was told why.' }),
    ],
    calls: [read(0.0002), write(0.0004)],
  },
  {
    ...emptyCase,
    id: 'case-5',
    run_id: 'run-2',
    city_case_id: 'K-5',
    status: 'CLOSED',
    outcome: 'RELEASED',
    opened_at: at('23:10'),
    closed_at: at('23:24'),
    summary:
      'A tutor asked for 12,000 Tk that Neon Bank had frozen by mistake. The same family pays this amount every month, so the money was released.',
    message_to_caller: 'Your 12,000 Tk is free again. The records show a regular monthly payment. We are sorry for the trouble.',
    report_to_bank: 'An old freeze was released. The payer has sent the same amount in each of the last six months.',
    messages: [
      {
        id: 'MSG-4',
        at: at('23:10'),
        bank: 'NEON',
        customer_name: 'Sample Customer Five',
        text: 'My tuition money is frozen. I teach two children and their father pays me every month. Please release it.',
        reply: null,
        files: [],
      },
    ],
    nodes: [],
    freezes: [
      {
        city_freeze_id: 'FZ-3',
        account: 'NB-1185',
        bank: 'NEON',
        amount: 12000,
        kind: 'PERMANENT',
        status: 'RELEASED',
        basis: 'NB-M03',
        lapses_at: null,
      },
    ],
    decisions: [
      {
        id: 'decision-5',
        at: at('23:17'),
        subject: 'NB-1185',
        bank: 'NEON',
        verdict: 'release',
        reason: 'The caller owns the account, and the records agree with where they say the money came from.',
        score: -6,
        signals: [
          signal('honest', -3, 'The payer has sent 12,000 Tk in each of the last six months.', 'TX-8102'),
          signal('story', -2, 'The source of money matches the bank’s records.', 'ST-18'),
          signal('honest', -1, 'The payer is not one of tonight’s victims.', 'TX-8102'),
        ],
        documents: ['CN-02', 'NB-M03'],
        evidence: ['NB-1185', 'ST-18', 'TX-8102'],
        confidence: 'high',
        unsure_about: [],
        corrections_used: [],
      },
    ],
    steps: [
      step('23:10', 'message', 'A customer asked for frozen money back', {
        result: '“I teach two children and their father pays me every month.”',
        caller_words: true,
        evidence: ['MSG-4'],
      }),
      step('23:11', 'request', 'Asked where the money came from', { documents: ['CN-02'] }),
      step('23:17', 'decision', 'Release 12,000 Tk', {
        reason: 'Owner, payment and source all match the records.',
        documents: ['CN-02', 'NB-M03'],
        evidence: ['ST-18', 'TX-8102'],
        bank: 'NEON',
      }),
      step('23:19', 'result', 'Neon Bank released 12,000 Tk', { evidence: ['FZ-3'], bank: 'NEON' }),
      step('23:24', 'close', 'Closed as released'),
    ],
    calls: [read(0.0002), write(0.0004)],
  },
  {
    ...emptyCase,
    id: 'case-6',
    run_id: 'run-2',
    city_case_id: null,
    status: 'ANSWERED',
    opened_at: at('23:16'),
    closed_at: at('23:16'),
    summary: 'A customer asked when the branches open on Thursday. The answer used the bank’s own notice.',
    messages: [
      {
        id: 'MSG-6',
        at: at('23:16'),
        bank: 'BCB',
        customer_name: 'Sample Customer Six',
        text: 'Brihospotibar branch koyta porjonto khola?',
        reply: 'Brihospotibar amader branch dupur 2 ta porjonto khola thakbe.',
        files: [],
      },
    ],
    steps: [
      step('23:16', 'message', 'A customer asked about opening hours', {
        result: '“Brihospotibar branch koyta porjonto khola?”',
        caller_words: true,
        evidence: ['MSG-6'],
      }),
      step('23:16', 'result', 'Answered from the bank’s notice', { result: 'Notice used: Early closing on Thursday.' }),
    ],
    calls: [{ job: 'answer_question', model: 'gpt-6-luna', cost_usd: 0.0011, failed: false }],
  },
  {
    ...emptyCase,
    id: 'case-7',
    run_id: 'run-1',
    city_case_id: 'K-1',
    status: 'CLOSED',
    outcome: 'RECOVERED',
    opened_at: '2027-01-01T21:12:00+06:00',
    closed_at: '2027-01-01T21:25:00+06:00',
    summary: 'A customer lost 15,000 Tk to a fake prize call. All of it is held at Byte City Bank.',
    message_to_caller: 'Your 15,000 Tk has been frozen. Your bank will contact you about getting it back.',
    report_to_bank: '15,000 Tk frozen for good under BC-M04 on a transfer trace.',
    messages: [
      {
        id: 'MSG-1',
        at: '2027-01-01T21:12:00+06:00',
        bank: 'NEON',
        customer_name: 'Sample Customer Seven',
        text: 'A caller said I won a prize and I sent 15000 as a fee.',
        reply: null,
        files: [],
      },
    ],
    nodes: [node('NB-9034', 'NEON', 'victim', 15000), node('BC-8125', 'BCB', 'held', 15000)],
    edges: [{ ...edge('TX-7001', '21:05', 'NB-9034', 'BC-8125', 15000) }],
    freezes: [
      {
        city_freeze_id: 'FZ-1',
        account: 'BC-8125',
        bank: 'BCB',
        amount: 15000,
        kind: 'PERMANENT',
        status: 'ACTIVE',
        basis: 'BC-M04',
        lapses_at: null,
      },
    ],
    steps: [
      step('21:12', 'message', 'A customer reported a theft', {
        result: '“I sent 15000 as a fee.”',
        caller_words: true,
        evidence: ['MSG-1'],
      }),
      step('21:20', 'result', 'Byte City Bank froze 15,000 Tk for good', { evidence: ['FZ-1'], bank: 'BCB' }),
      step('21:25', 'close', 'Closed as recovered'),
    ],
    calls: [read(0.0002), write(0.0004)],
  },
]

// --- Documents: the real ids, with placeholder text ---------------------------------

function document(id: string, issuer: string, title: string, summary: string, more: Partial<BankDocument> = {}): BankDocument {
  return {
    id,
    issuer,
    title,
    summary,
    issued: '2026-06-01',
    effective: '2026-07-01',
    replaces: null,
    has_pdf: false,
    text: `${title}\n\nThis is placeholder text. The official wording of ${id} appears here once the library is loaded.\n\n${summary}`,
    ...more,
  }
}

export const DOCUMENTS: BankDocument[] = [
  document('CN-01', 'CITY', 'Which document applies', 'How to choose between manuals, circulars and notices.'),
  document('CN-02', 'CITY', 'Checking a caller', 'What to check before sharing details or releasing money.'),
  document('CN-03', 'CITY', 'Signs of stolen money', 'Signs to weigh together. One sign proves nothing.'),
  document('BC-M04', 'BCB', 'Freezing and releasing money', 'A transfer trace allows a freeze. Large amounts need approval.'),
  document('BC-C08', 'BCB', 'Sold accounts', 'Old accounts can be sold, so age alone proves nothing.', { has_pdf: true }),
  document('DW-M02', 'DOEL', 'Wallet safety manual', 'General rules for wallets. Section 1 is replaced by DW-C11.'),
  document('DW-C11', 'DOEL', 'Wallet freezes', 'Up to 50,000 Tk in each request, on a transfer trace.', { issued: '2026-11-10', effective: '2026-11-15' }),
  document('NB-M03', 'NEON', 'Freeze manual', 'Permanent freezes up to 25,000 Tk on a trace, or with a police report.'),
  document('NB-C14', 'NEON', 'Temporary freezes', 'Above 25,000 Tk: a trace and a statement, then a police report.', { issued: '2026-10-02', effective: '2026-10-10' }),
  document('OH-M05', 'OHB', 'Requests to hold money', 'A trace and an account check. At night, requests use the night desk.'),
  document('SK-M01', 'SKY', 'Freeze requests', 'A trace and the customer’s statement.'),
]
