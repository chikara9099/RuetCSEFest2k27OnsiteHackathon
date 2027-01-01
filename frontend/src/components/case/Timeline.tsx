import { useState } from 'react'
import { References } from '@/components/References'
import { Choices, Empty } from '@/components/ui'
import { time } from '@/lib/format'
import { STEP_KINDS } from '@/lib/labels'
import type { Step } from '@/lib/types'

function StepLine({ step }: { step: Step }) {
  return (
    <li className="grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-4 border-b border-line py-4 sm:grid-cols-[3.5rem_6rem_minmax(0,1fr)]">
      <time dateTime={step.at} className="font-bold tabular-nums">
        {time(step.at)}
      </time>
      <span className={`hidden sm:block ${step.failed ? 'font-bold text-lost' : 'text-quiet'}`}>{STEP_KINDS[step.kind]}</span>
      <div>
        <p className={`font-medium ${step.failed ? 'text-lost' : ''}`}>
          {step.title}
          {step.account && !step.title.includes(step.account) && `, account ${step.account}`}
        </p>
        {step.reason && <p className="mt-1">Why: {step.reason}</p>}
        {step.result && <p className="mt-1 text-quiet">{step.result}</p>}
        {step.kind === 'decision' && !step.reason && (
          <p className="mt-1 text-quiet">About an account at another bank. Each bank reads the reasons for its own accounts.</p>
        )}
        {step.caller_words_hidden && <p className="mt-1 text-quiet">The caller’s words stay with their own bank.</p>}
        <References documents={step.documents} evidence={step.evidence} />
      </div>
    </li>
  )
}

const FILTERS = [
  { value: 'all', text: 'Every step' },
  { value: 'decision', text: 'Decisions' },
  { value: 'failed', text: 'Problems' },
] as const
type Filter = (typeof FILTERS)[number]['value']

export function Timeline({ steps }: { steps: Step[] }) {
  const [filter, setFilter] = useState<Filter>('all')
  const shown = steps.filter(
    (step) => filter === 'all' || (filter === 'failed' ? step.failed : step.kind === 'decision'),
  )
  return (
    <>
      <Choices label="Show" options={[...FILTERS]} value={filter} onChange={setFilter} />
      {shown.length === 0 ? (
        <div className="mt-4">
          <Empty>{filter === 'failed' ? 'Nothing went wrong in this case.' : 'Nothing to show yet.'}</Empty>
        </div>
      ) : (
        <ol className="mt-2">
          {shown.map((step) => (
            <StepLine key={step.id} step={step} />
          ))}
        </ol>
      )}
    </>
  )
}
