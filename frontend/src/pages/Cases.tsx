import { Link, useSearchParams } from 'react-router-dom'
import { CaseLabels } from '@/components/CaseLabels'
import { Choices, Empty, Loaded, PageTitle } from '@/components/ui'
import { caseName, summaryOf, taka, time } from '@/lib/format'
import { usePortal } from '@/lib/portal'
import { useCases } from '@/lib/queries'
import type { CaseRow } from '@/lib/types'

const FILTERS: { value: string; text: string; keep: (row: CaseRow) => boolean }[] = [
  { value: 'all', text: 'All', keep: () => true },
  { value: 'urgent', text: 'Urgent', keep: (row) => row.urgent.length > 0 },
  { value: 'unsure', text: 'Unsure', keep: (row) => row.unsure.length > 0 },
  { value: 'open', text: 'Open', keep: (row) => row.status === 'OPEN' },
  { value: 'closed', text: 'Finished', keep: (row) => row.status !== 'OPEN' },
]

/** What needs an officer first: urgent, then open, then the newest. */
const rank = (row: CaseRow) => (row.urgent.length > 0 ? 0 : row.status === 'OPEN' ? 1 : 2)
const byNeed = (a: CaseRow, b: CaseRow) => rank(a) - rank(b) || b.opened_at.localeCompare(a.opened_at)

function CaseLine({ row }: { row: CaseRow }) {
  const { home } = usePortal()
  return (
    <li className="border-b border-line">
      <Link to={`${home}/cases/${row.id}`} className="-mx-3 block rounded-md px-3 py-4 hover:bg-wash">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-lg font-bold">{caseName(row)}</span>
          <CaseLabels row={row} />
          <span className="text-quiet">{time(row.opened_at)}</span>
          {row.money.stolen > 0 && (
            <span className="ml-auto font-medium">
              {taka(row.money.held)} held of {taka(row.money.stolen)}
            </span>
          )}
        </div>
        <p className="mt-1 max-w-3xl">{summaryOf(row)}</p>
        {row.urgent.map((reason) => (
          <p key={reason} className="mt-1 font-medium text-lost">
            {reason}
          </p>
        ))}
      </Link>
    </li>
  )
}

export function Cases() {
  const { me, run } = usePortal()
  const [params, setParams] = useSearchParams()
  const filter = params.get('show') ?? 'all'
  const cases = useCases(run?.id)
  const keep = FILTERS.find((item) => item.value === filter)?.keep ?? (() => true)

  return (
    <>
      <PageTitle title="Cases">
        {me.role === 'ADMIN'
          ? 'Every case in this run. The service handles them by itself.'
          : 'Cases where your customer wrote to us, or where the money touched your bank. The service handles them by itself.'}
      </PageTitle>
      {!run ? (
        <Empty>Cases appear here when a run starts.</Empty>
      ) : (
        <Loaded query={cases}>
          {(rows) => {
            const shown = rows.filter(keep).sort(byNeed)
            return (
              <>
                <Choices
                  label="Filter cases"
                  value={filter}
                  onChange={(show) => setParams({ show }, { replace: true })}
                  options={FILTERS.map(({ value, text, keep }) => ({ value, text: `${text} ${rows.filter(keep).length}` }))}
                />
                {shown.length === 0 ? (
                  <div className="mt-4">
                    <Empty>No cases here.</Empty>
                  </div>
                ) : (
                  <ul className="mt-3">
                    {shown.map((row) => (
                      <CaseLine key={row.id} row={row} />
                    ))}
                  </ul>
                )}
              </>
            )
          }}
        </Loaded>
      )}
    </>
  )
}
