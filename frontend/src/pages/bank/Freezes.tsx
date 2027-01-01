import { FreezeTable } from '@/components/FreezeTable'
import { Empty, Loaded, PageTitle } from '@/components/ui'
import { usePortal } from '@/lib/portal'
import { useFreezes } from '@/lib/queries'
import type { Freeze } from '@/lib/types'

/** The freeze that ends first is on top. Then the other active ones, then the finished ones. */
const rank = (freeze: Freeze) => (['LAPSED', 'RELEASED'].includes(freeze.status) ? 2 : freeze.lapses_at ? 0 : 1)
const byDeadline = (a: Freeze, b: Freeze) =>
  rank(a) - rank(b) || (a.lapses_at ?? '').localeCompare(b.lapses_at ?? '') || b.amount - a.amount

export function Freezes() {
  const { run } = usePortal()
  const freezes = useFreezes(run?.id)
  return (
    <>
      <PageTitle title="Freezes">Money held in accounts at your bank. Only the stolen amount is held, never the whole balance.</PageTitle>
      {!run ? (
        <Empty>Freezes appear here when a run starts.</Empty>
      ) : (
        <Loaded query={freezes}>
          {(rows) =>
            rows.length === 0 ? (
              <Empty>No money is frozen at your bank in this run.</Empty>
            ) : (
              <FreezeTable freezes={rows.toSorted(byDeadline)} now={run.city_now} showCase />
            )
          }
        </Loaded>
      )}
    </>
  )
}
