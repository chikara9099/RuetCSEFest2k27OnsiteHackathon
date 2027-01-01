import type { UseQueryResult } from '@tanstack/react-query'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import type { Tone } from '@/lib/labels'

const TONES: Record<Tone, string> = {
  good: 'bg-held/10 text-held',
  warn: 'bg-free/10 text-free',
  bad: 'bg-lost/10 text-lost',
  info: 'bg-action/10 text-action',
  plain: 'bg-wash text-quiet',
}

export function Badge({ tone = 'plain', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-block rounded px-2 py-0.5 text-sm font-medium whitespace-nowrap ${TONES[tone]}`}>{children}</span>
  )
}

const LOOKS = {
  main: 'bg-action text-white hover:bg-action/90',
  quiet: 'border border-line bg-white hover:bg-wash',
  danger: 'border border-lost/40 bg-white text-lost hover:bg-lost/5',
}

export function Button({
  look = 'quiet',
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { look?: keyof typeof LOOKS }) {
  return (
    <button
      type="button"
      className={`min-h-10 rounded-md px-4 py-2 font-medium disabled:opacity-50 ${LOOKS[look]} ${className}`}
      {...rest}
    />
  )
}

export const inputStyle = 'block min-h-11 w-full rounded-md border border-line bg-white px-3 py-2 text-base'

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-quiet">{hint}</span>}
    </label>
  )
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="mb-6">
      <title>{`${title} | Golden Hour`}</title>
      <h1 className="text-3xl leading-tight font-bold">{title}</h1>
      {children && <p className="mt-1 max-w-2xl text-quiet">{children}</p>}
    </header>
  )
}

export function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="mt-10 first:mt-0">
      <h2 className="text-xl font-bold">{title}</h2>
      {note && <p className="mt-1 max-w-2xl text-quiet">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-md bg-wash px-4 py-8 text-center text-quiet">{children}</p>
}

export function Problem({ error }: { error: Error | null }) {
  if (!error) return null
  return (
    <p role="alert" className="rounded-md bg-lost/10 px-4 py-3 text-lost">
      {error.message}
    </p>
  )
}

/** Shows old data while a poll fails, and says so, because the numbers may no longer be true. */
export function Loaded<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.data === undefined) {
    return query.isError ? <Problem error={query.error} /> : <p className="py-8 text-quiet">Loading…</p>
  }
  return (
    <>
      {query.isError && (
        <p role="status" className="mb-4 rounded-md bg-free/10 px-4 py-3 text-free">
          The server does not answer. This is the last data we received.
        </p>
      )}
      {children(query.data)}
    </>
  )
}

/** On a phone each row becomes a card, and `data-label` on a cell names it there. */
export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="stacks w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-line text-sm text-quiet">
            {head.map((name) => (
              <th key={name} className="py-2 pr-4 font-medium">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="[&_td]:py-3 [&_td]:pr-4 [&_td]:align-top [&_tr]:border-b [&_tr]:border-line">{children}</tbody>
      </table>
    </div>
  )
}

export function Choices<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: { value: T; text: string }[]
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`min-h-10 rounded-md px-3 font-medium ${
            option.value === value ? 'bg-navy text-white' : 'bg-wash text-ink hover:bg-line'
          }`}
        >
          {option.text}
        </button>
      ))}
    </div>
  )
}
