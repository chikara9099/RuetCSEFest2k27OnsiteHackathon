import { Badge, Button, Empty, Loaded, PageTitle, Problem } from '@/components/ui'
import { BANK_NAMES, date, time } from '@/lib/format'
import { signName, VERDICTS } from '@/lib/labels'
import { useCorrections, useSetLearning } from '@/lib/queries'
import type { Correction } from '@/lib/types'

function CorrectionItem({ correction }: { correction: Correction }) {
  const setLearning = useSetLearning()
  const { id, learning } = correction
  return (
    <li className="flex flex-wrap items-start justify-between gap-4 border-b border-line py-5">
      <div className="max-w-2xl min-w-0">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h2 className="text-lg font-bold">{BANK_NAMES[correction.bank]}</h2>
          <Badge tone={learning ? 'good' : 'plain'}>{learning ? 'Learning from it' : 'Ignored'}</Badge>
        </div>
        <p className="mt-1">{correction.reason}</p>
        <p className="mt-1 text-quiet">
          Wrong decision: {VERDICTS[correction.verdict_was].text.toLowerCase()}.
          {correction.signs.length > 0 && ` Signs: ${correction.signs.map(signName).join(', ')}.`}
        </p>
        <p className="mt-1 text-sm text-quiet">
          {correction.officer}, {date(correction.at)}, {time(correction.at)}
        </p>
        <Problem error={setLearning.error} />
      </div>
      <Button disabled={setLearning.isPending} onClick={() => setLearning.mutate({ id, learning: !learning })}>
        {learning ? 'Stop learning from it' : 'Learn from it again'}
      </Button>
    </li>
  )
}

export function Learning() {
  const corrections = useCorrections()
  return (
    <>
      <PageTitle title="Learning">
        What officers told us was wrong. Later decisions at the same bank learn from it, in small steps. If a correction looks
        mistaken or dishonest, stop learning from it. It stays on record.
      </PageTitle>
      <Loaded query={corrections}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty>No officer has marked a decision as wrong yet.</Empty>
          ) : (
            <ul>
              {rows.map((correction) => (
                <CorrectionItem key={correction.id} correction={correction} />
              ))}
            </ul>
          )
        }
      </Loaded>
    </>
  )
}
