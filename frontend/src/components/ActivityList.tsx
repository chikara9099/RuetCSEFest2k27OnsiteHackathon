import { Link } from 'react-router-dom'
import { Empty } from '@/components/ui'
import { BANK_NAMES, time } from '@/lib/format'
import { STEP_KINDS } from '@/lib/labels'
import type { ActivityItem } from '@/lib/types'

export function ActivityList({ items }: { items: ActivityItem[] }) {
  if (items.length === 0) return <Empty>Nothing to show.</Empty>
  return (
    <ul>
      {items.map((item) => (
        <li key={item.id} className="grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-4 border-b border-line py-3">
          <time dateTime={item.at} className="font-bold tabular-nums">
            {time(item.at)}
          </time>
          <div>
            <p className={`font-medium ${item.failed ? 'text-lost' : ''}`}>{item.title}</p>
            {item.result && <p className="text-quiet">{item.result}</p>}
            <p className="text-sm text-quiet">
              <Link to={`/admin/cases/${item.case_id}`} className="text-action underline underline-offset-2">
                {item.city_case_id ? `Case ${item.city_case_id}` : 'Message without a case'}
              </Link>
              , {STEP_KINDS[item.kind].toLowerCase()}
              {item.bank && `, ${BANK_NAMES[item.bank]}`}
            </p>
          </div>
        </li>
      ))}
    </ul>
  )
}
