import { taka } from '@/lib/format'
import type { Money } from '@/lib/types'

const PARTS = [
  { key: 'held', text: 'Held', bar: 'bg-held', ink: 'text-held' },
  { key: 'free', text: 'Not held yet', bar: 'bg-free', ink: 'text-free' },
  { key: 'cashed', text: 'Lost as cash', bar: 'bg-lost', ink: 'text-lost' },
  { key: 'spent', text: 'Spent in shops', bar: 'bg-spent', ink: 'text-spent' },
] as const

/** Where the stolen money is now. The parts never add up to more than what was stolen. */
export function MoneyBar({ money }: { money: Money }) {
  const parts = PARTS.filter((part) => money[part.key] > 0)
  return (
    <div>
      <p className="text-quiet">
        <strong className="text-3xl font-bold text-ink">{taka(money.stolen)}</strong> stolen
      </p>
      <div aria-hidden className="mt-3 flex h-4 gap-0.5 overflow-hidden rounded bg-wash">
        {parts.map((part) => (
          <div key={part.key} className={part.bar} style={{ flexGrow: money[part.key], flexBasis: 0 }} />
        ))}
      </div>
      <dl className="mt-3 flex flex-wrap gap-x-10 gap-y-3">
        {parts.map((part) => (
          <div key={part.key}>
            <dt className={`font-medium ${part.ink}`}>{part.text}</dt>
            <dd className="text-xl font-bold">{taka(money[part.key])}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
