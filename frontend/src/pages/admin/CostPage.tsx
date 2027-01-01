import { Link } from 'react-router-dom'
import { Empty, Loaded, PageTitle, Section, Table } from '@/components/ui'
import { caseName, dollars, plural, summaryOf } from '@/lib/format'
import { jobName } from '@/lib/labels'
import { usePortal } from '@/lib/portal'
import { useCosts } from '@/lib/queries'
import type { CostLine } from '@/lib/types'

function CostBars({ lines }: { lines: CostLine[] }) {
  const most = Math.max(...lines.map((line) => line.cost_usd), Number.EPSILON)
  return (
    <ul className="space-y-4">
      {lines.map((line) => (
        <li key={line.name}>
          <div className="flex justify-between gap-4">
            <span className="font-medium">{jobName(line.name)}</span>
            <span className="tabular-nums">
              {dollars(line.cost_usd)} <span className="text-quiet">in {plural(line.calls, 'call')}</span>
            </span>
          </div>
          <div aria-hidden className="mt-1 h-2 rounded bg-wash">
            <div className="h-2 rounded bg-action" style={{ width: `${(line.cost_usd / most) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}

export function CostPage() {
  const { run } = usePortal()
  const costs = useCosts(run?.id)
  return (
    <>
      <PageTitle title="LLM cost">Our estimate for this run, from the tokens of each call and the published prices.</PageTitle>
      {!run ? (
        <Empty>Costs appear here when a run starts.</Empty>
      ) : (
        <Loaded query={costs}>
          {(data) => (
            <>
              <p className="text-quiet">
                <strong className="text-3xl font-bold text-ink">{dollars(data.total_usd)}</strong> for {plural(data.calls, 'call')},{' '}
                {data.failed_calls} failed
              </p>
              <div className="mt-8 grid gap-10 md:grid-cols-2">
                <div>
                  <Section title="By job">
                    <CostBars lines={data.by_job} />
                  </Section>
                </div>
                <div>
                  <Section title="By model">
                    <CostBars lines={data.by_model} />
                  </Section>
                </div>
              </div>
              <Section title="By case">
                <Table head={['Case', 'What happened', 'Calls', 'Cost']}>
                  {data.by_case.map((line) => (
                    <tr key={line.case_id}>
                      <td>
                        <Link to={`/admin/cases/${line.case_id}`} className="text-action underline underline-offset-2">
                          {caseName(line)}
                        </Link>
                      </td>
                      <td className="max-w-xl">{summaryOf(line)}</td>
                      <td data-label="Calls">{line.calls}</td>
                      <td data-label="Cost" className="font-medium tabular-nums">{dollars(line.cost_usd)}</td>
                    </tr>
                  ))}
                </Table>
              </Section>
            </>
          )}
        </Loaded>
      )}
    </>
  )
}
