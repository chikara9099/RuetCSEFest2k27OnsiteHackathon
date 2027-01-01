import { Link } from 'react-router-dom'
import { Badge, Table } from '@/components/ui'
import { BANK_NAMES, caseName, minutesUntil, plural, taka, time } from '@/lib/format'
import { FREEZE_STATUSES } from '@/lib/labels'
import { usePortal } from '@/lib/portal'
import type { Freeze } from '@/lib/types'

function TimeLeft({ freeze, now }: { freeze: Freeze; now: string | null }) {
  if (freeze.kind === 'PERMANENT') return <>Permanent</>
  if (freeze.status !== 'ACTIVE' || !freeze.lapses_at || !now) return <>Temporary</>
  const left = minutesUntil(freeze.lapses_at, now)
  return (
    <span className={left <= 8 ? 'font-bold text-lost' : ''}>
      {plural(left, 'minute')} left, until {time(freeze.lapses_at)}
    </span>
  )
}

export function FreezeTable({ freezes, now, showCase }: { freezes: Freeze[]; now: string | null; showCase?: boolean }) {
  const { home } = usePortal()
  return (
    <Table head={['Account', 'Amount', 'How long', 'Status', 'Rule', ...(showCase ? ['Case'] : [])]}>
      {freezes.map((freeze) => (
        <tr key={freeze.id}>
          <td>
            <span className="font-medium">{freeze.account}</span>
            <span className="block text-sm text-quiet">{BANK_NAMES[freeze.bank]}</span>
          </td>
          <td className="font-medium whitespace-nowrap">{taka(freeze.amount)}</td>
          <td>
            <TimeLeft freeze={freeze} now={now} />
          </td>
          <td>
            <Badge tone={FREEZE_STATUSES[freeze.status].tone}>{FREEZE_STATUSES[freeze.status].text}</Badge>
          </td>
          <td>{freeze.basis}</td>
          {showCase && (
            <td>
              {freeze.case_id && (
                <Link to={`${home}/cases/${freeze.case_id}`} className="text-action underline underline-offset-2">
                  {caseName(freeze)}
                </Link>
              )}
            </td>
          )}
        </tr>
      ))}
    </Table>
  )
}
