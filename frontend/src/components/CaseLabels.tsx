import { Badge } from '@/components/ui'
import { OUTCOMES } from '@/lib/labels'
import type { CaseRow } from '@/lib/types'

export function CaseLabels({ row }: { row: CaseRow }) {
  return (
    <span className="inline-flex flex-wrap gap-1.5">
      {row.urgent.length > 0 && <Badge tone="bad">Urgent</Badge>}
      {row.unsure.length > 0 && <Badge tone="warn">Unsure</Badge>}
      {row.status === 'OPEN' && <Badge tone="info">Open</Badge>}
      {row.status === 'ANSWERED' && <Badge>Answered</Badge>}
      {row.outcome && <Badge tone={OUTCOMES[row.outcome].tone}>{OUTCOMES[row.outcome].text}</Badge>}
    </span>
  )
}
