import { useState } from 'react'
import { ActivityList } from '@/components/ActivityList'
import { Choices, Empty, Loaded, PageTitle, Section } from '@/components/ui'
import { BANK_IDS, BANK_NAMES } from '@/lib/format'
import { usePortal } from '@/lib/portal'
import { useActivity } from '@/lib/queries'

const BANKS = [{ value: 'all', text: 'All banks' }, ...BANK_IDS.map((id) => ({ value: id as string, text: BANK_NAMES[id] }))]

export function Activity() {
  const { run } = usePortal()
  const [bank, setBank] = useState('all')
  const activity = useActivity(run?.id)
  return (
    <>
      <PageTitle title="Activity">What the service did across all banks, with failures first.</PageTitle>
      {!run ? (
        <Empty>Activity appears here when a run starts.</Empty>
      ) : (
        <Loaded query={activity}>
          {(items) => {
            const shown = items.filter((item) => bank === 'all' || item.bank === bank)
            return (
              <>
                <Choices label="Bank" options={BANKS} value={bank} onChange={setBank} />
                <div className="mt-8">
                  <Section title="What failed">
                    <ActivityList items={shown.filter((item) => item.failed)} />
                  </Section>
                  <Section title="Everything else">
                    <ActivityList items={shown.filter((item) => !item.failed)} />
                  </Section>
                </div>
              </>
            )
          }}
        </Loaded>
      )}
    </>
  )
}
