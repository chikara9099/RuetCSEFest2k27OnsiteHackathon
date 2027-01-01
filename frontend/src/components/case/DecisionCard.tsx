import { type FormEvent, useState } from 'react'
import { References } from '@/components/References'
import { Badge, Button, Field, inputStyle, Problem } from '@/components/ui'
import { BANK_NAMES, time } from '@/lib/format'
import { decisionTitle, SIGNAL_GROUPS, teachesLaterCases } from '@/lib/labels'
import { useCorrectDecision } from '@/lib/queries'
import type { Decision, Signal } from '@/lib/types'

function Signals({ title, signals }: { title: string; signals: Signal[] }) {
  return (
    <div>
      <h4 className="font-bold">{title}</h4>
      {signals.length === 0 && <p className="mt-1 text-quiet">Nothing found.</p>}
      <ul className="mt-1 space-y-2">
        {signals.map((signal) => (
          <li key={`${signal.name}-${signal.sentence}`} className="grid grid-cols-[2.25rem_minmax(0,1fr)]">
            <span className={`font-bold tabular-nums ${signal.points > 0 ? 'text-lost' : 'text-held'}`}>
              {signal.points > 0 ? `+${signal.points}` : `−${Math.abs(signal.points)}`}
            </span>
            <span>
              {signal.sentence}
              <span className="block text-sm text-quiet">
                {[SIGNAL_GROUPS[signal.group], ...signal.evidence].join(', ')}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function CorrectionForm({ decision }: { decision: Decision }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const correct = useCorrectDecision()

  function submit(event: FormEvent) {
    event.preventDefault()
    correct.mutate({ decisionId: decision.id, reason })
  }

  if (!open) return <Button onClick={() => setOpen(true)}>Mark as wrong</Button>
  return (
    <form onSubmit={submit} className="space-y-3">
      <Field
        label="What is wrong with this decision?"
        hint={
          teachesLaterCases(decision)
            ? 'Later decisions at your bank with such signs can move by one point, and they show your reason. This case and its freezes do not change.'
            : 'We keep your reason with this decision. This case does not change, and later cases do not learn from it yet.'
        }
      >
        <textarea
          className={inputStyle}
          rows={3}
          required
          minLength={10}
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
      <Problem error={correct.error} />
      <div className="flex gap-2">
        <Button type="submit" look="main" disabled={correct.isPending || reason.trim().length < 10}>
          Save correction
        </Button>
        <Button onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  )
}

export function DecisionCard({ decision }: { decision: Decision }) {
  return (
    <article className="rounded-md border border-line p-5">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h3 className="text-lg font-bold">{decisionTitle(decision)}</h3>
        <Badge tone={decision.confidence === 'high' ? 'good' : 'warn'}>{decision.confidence} confidence</Badge>
        <span className="text-quiet">
          {BANK_NAMES[decision.bank]}, {time(decision.at)}
          {decision.score !== null && `, score ${decision.score}`}
        </span>
      </header>
      <p className="mt-2 max-w-3xl">{decision.reason}</p>

      {decision.unsure_about.length > 0 && (
        <div className="mt-4 rounded-md bg-free/10 px-4 py-3">
          <h4 className="font-bold text-free">What we are unsure about</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {decision.unsure_about.map((doubt) => (
              <li key={doubt}>{doubt}</li>
            ))}
          </ul>
        </div>
      )}

      {decision.signals.length > 0 && (
        <div className="mt-5 grid gap-6 md:grid-cols-2">
          <Signals title="Points to theft" signals={decision.signals.filter((signal) => signal.points > 0)} />
          <Signals title="Points to an honest account" signals={decision.signals.filter((signal) => signal.points <= 0)} />
        </div>
      )}

      {decision.corrections_used.map((used) => (
        <p key={used.id} className="mt-4 rounded-md bg-action/10 px-4 py-3">
          <strong>Used officer correction:</strong> {used.reason}
        </p>
      ))}
      <References documents={decision.documents} evidence={decision.evidence} />

      {decision.correction && (
        <p className="mt-4 rounded-md bg-wash px-4 py-3">
          <strong>Marked as wrong</strong> by {decision.correction.by} at {time(decision.correction.at)}: {decision.correction.reason}
        </p>
      )}
      {decision.can_correct && (
        <div className="mt-4">
          <CorrectionForm decision={decision} />
        </div>
      )}
    </article>
  )
}
