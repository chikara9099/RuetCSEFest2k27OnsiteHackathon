import { Link } from 'react-router-dom'
import { ActivityList } from '@/components/ActivityList'
import { MoneyBar } from '@/components/MoneyBar'
import { Empty, Loaded, PageTitle, Section } from '@/components/ui'
import { dollars } from '@/lib/format'
import { usePortal } from '@/lib/portal'
import { useActivity, useBanks, useOverview } from '@/lib/queries'

function Figure({ name, value, to }: { name: string; value: string | number; to: string }) {
  return (
    <Link to={to} className="block rounded-md bg-wash px-4 py-3 hover:bg-line">
      <span className="block text-2xl font-bold">{value}</span>
      <span className="text-quiet">{name}</span>
    </Link>
  )
}

export function Overview() {
  const { run } = usePortal()
  const overview = useOverview(run?.id)
  const activity = useActivity(run?.id)
  const waiting = useBanks(run?.id).data?.filter((bank) => bank.status === 'WAITING') ?? []

  if (!run) {
    return (
      <>
        <PageTitle title="Overview" />
        <Empty>Figures appear here when a run starts.</Empty>
      </>
    )
  }
  return (
    <>
      <PageTitle title="Overview" />
      {waiting.length > 0 && (
        <p className="mb-6 rounded-md bg-free/10 px-4 py-3">
          {waiting.map((bank) => bank.name).join(', ')} {waiting.length === 1 ? 'is' : 'are'} waiting for approval.{' '}
          <Link to="/admin/banks" className="text-action underline underline-offset-2">
            Open banks
          </Link>
        </p>
      )}
      <Loaded query={overview}>
        {(data) => (
          <>
            <MoneyBar money={data.money} />
            <div className="mt-8 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
              <Figure name="Open cases" value={data.open_cases} to="/admin/cases?show=open" />
              <Figure name="Urgent" value={data.urgent_cases} to="/admin/cases?show=urgent" />
              <Figure name="Unsure" value={data.unsure_cases} to="/admin/cases?show=unsure" />
              <Figure name="Finished" value={data.closed_cases} to="/admin/cases?show=closed" />
              <Figure name="Failures" value={data.failures} to="/admin/activity" />
              <Figure name="LLM cost" value={dollars(data.llm_cost_usd)} to="/admin/costs" />
            </div>
          </>
        )}
      </Loaded>
      <div className="mt-10">
        <Section title="Latest activity">
          <Loaded query={activity}>{(items) => <ActivityList items={items.slice(0, 8)} />}</Loaded>
        </Section>
      </div>
    </>
  )
}
