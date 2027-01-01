import { Link } from 'react-router-dom'
import { DocumentLink } from '@/components/References'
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
          <td data-label="Amount" className="font-medium whitespace-nowrap">{taka(freeze.amount)}</td>
          <td data-label="How long">
            <TimeLeft freeze={freeze} now={now} />
          </td>
          <td data-label="Status">
            <Badge tone={FREEZE_STATUSES[freeze.status].tone}>{FREEZE_STATUSES[freeze.status].text}</Badge>
          </td>
          <td data-label="Rule">{freeze.basis ? <DocumentLink id={freeze.basis} /> : 'Not recorded'}</td>
          {showCase && (
            <td data-label="Case">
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
