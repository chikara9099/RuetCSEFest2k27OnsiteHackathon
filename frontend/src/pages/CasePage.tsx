import { Link, useParams } from 'react-router-dom'
import { CallerPanel } from '@/components/case/CallerPanel'
import { DecisionCard } from '@/components/case/DecisionCard'
import { MoneyMap } from '@/components/case/MoneyMap'
import { Timeline } from '@/components/case/Timeline'
import { CaseLabels } from '@/components/CaseLabels'
import { FreezeTable } from '@/components/FreezeTable'
import { MoneyBar } from '@/components/MoneyBar'
import { Empty, Loaded, Section } from '@/components/ui'
import { caseName, dollars, summaryOf, time } from '@/lib/format'
import { VIEWER_NOTES } from '@/lib/labels'
import { usePortal } from '@/lib/portal'
import { useCase } from '@/lib/queries'
import type { CaseDetail, CaseLink } from '@/lib/types'

function Attention({ detail }: { detail: CaseDetail }) {
  // Two freezes or two accounts can give the same sentence. Once is enough.
  const urgent = [...new Set(detail.urgent)]
  const unsure = [...new Set(detail.unsure)]
  if (urgent.length + unsure.length === 0) return null
  return (
    <div className="mt-6 grid gap-4 md:grid-cols-2">
      {urgent.length > 0 && (
        <div className="rounded-md bg-lost/10 px-4 py-3">
          <h2 className="font-bold text-lost">Urgent</h2>
          {urgent.map((reason) => (
            <p key={reason}>{reason}</p>
          ))}
        </div>
      )}
      {unsure.length > 0 && (
        <div className="rounded-md bg-free/10 px-4 py-3">
          <h2 className="font-bold text-free">What we are unsure about</h2>
          {unsure.map((reason) => (
            <p key={reason}>{reason}</p>
          ))}
        </div>
      )}
    </div>
  )
}

function LinkedCase({ link }: { link: CaseLink }) {
  const { home } = usePortal()
  return (
    <li>
      {link.can_open ? (
        <Link to={`${home}/cases/${link.case_id}`} className="text-action underline underline-offset-2">
          Linked to {caseName(link)}
        </Link>
      ) : (
        'Linked to a case at other banks'
      )}{' '}
      through account {link.account}
    </li>
  )
}

function CaseBody({ detail }: { detail: CaseDetail }) {
  const knowsCaller = detail.viewer === 'caller_bank'
  return (
    <>
      <header>
        <title>{`Case ${caseName(detail)} | CiverBank`}</title>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl font-bold">{detail.city_case_id ? `Case ${detail.city_case_id}` : 'Message without a case'}</h1>
          <CaseLabels row={detail} />
        </div>
        <p className="mt-3 max-w-3xl text-lg">{summaryOf(detail)}</p>
        <p className="mt-2 text-quiet">
          Opened {time(detail.opened_at)}
          {detail.closed_at && `, closed ${time(detail.closed_at)}`}. LLM cost {dollars(detail.llm_cost_usd)}.
        </p>
      </header>
      <Attention detail={detail} />

      <div className="mt-8">
        {detail.money.stolen > 0 && <MoneyBar money={detail.money} />}
        {detail.links.length > 0 && (
          <ul className="mt-5 rounded-md bg-action/10 px-4 py-3">
            {detail.links.map((link) => (
              <LinkedCase key={`${link.case_id}-${link.account}`} link={link} />
            ))}
          </ul>
        )}
      </div>

      {detail.money_map.nodes.length > 0 && (
        <Section title="Where the money went">
          <MoneyMap map={detail.money_map} />
        </Section>
      )}
      {detail.freezes.length > 0 && (
        <Section title="What was frozen">
          <FreezeTable freezes={detail.freezes} now={detail.city_now} />
        </Section>
      )}
      <Section title="Why we decided this">
        {detail.decisions.length === 0 ? (
          <Empty>
            {detail.viewer === 'admin'
              ? 'No decision was made in this case yet.'
              : 'No decision was made about your bank in this case. Each bank reads the reasons for its own accounts.'}
          </Empty>
        ) : (
          <div className="space-y-4">
            {detail.decisions.map((decision) => (
              <DecisionCard key={decision.id} decision={decision} />
            ))}
          </div>
        )}
      </Section>
      {knowsCaller && (
        <Section title="What the caller wrote">
          <div className="max-w-3xl">
            <CallerPanel detail={detail} />
          </div>
        </Section>
      )}
      <Section title="Step by step">
        <Timeline steps={detail.steps} />
      </Section>
      <p className="mt-10 max-w-3xl text-quiet">What you can see: {VIEWER_NOTES[detail.viewer]}</p>
    </>
  )
}

export function CasePage() {
  const { id = '' } = useParams()
  const { home } = usePortal()
  const detail = useCase(id)
  return (
    <>
      <Link to={`${home}/cases`} className="mb-4 inline-block text-action underline underline-offset-2">
        All cases
      </Link>
      {/* The key resets half-written forms when a linked case opens. */}
      <Loaded query={detail}>{(data) => <CaseBody key={data.id} detail={data} />}</Loaded>
    </>
  )
}
