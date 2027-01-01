import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { Button, Problem } from '@/components/ui'
import { usesSampleData } from '@/lib/api'
import { BANK_NAMES, minutesUntil, time } from '@/lib/format'
import { homeOf, type Portal } from '@/lib/portal'
import { useRuns, useSignOut } from '@/lib/queries'
import type { Me, Run } from '@/lib/types'

const PAGES = {
  '/admin': [
    ['overview', 'Overview'],
    ['banks', 'Banks'],
    ['cases', 'Cases'],
    ['activity', 'Activity'],
    ['learning', 'Learning'],
    ['costs', 'LLM cost'],
    ['documents', 'Documents'],
  ],
  '/bank': [
    ['cases', 'Cases'],
    ['freezes', 'Freezes'],
    ['notices', 'Notices'],
    ['documents', 'Documents'],
  ],
}

function CityClock({ run }: { run: Run }) {
  if (!run.city_now) return <p className="text-quiet">Waiting for the run to start</p>
  const ended = run.status === 'ENDED'
  return (
    <p>
      <strong className="text-xl font-bold tabular-nums">{time(run.city_now)}</strong>{' '}
      <span className="text-quiet">
        {ended || !run.ends_at ? 'Run ended' : `city time, ${minutesUntil(run.ends_at, run.city_now)} minutes left`}
      </span>
    </p>
  )
}

function RunPicker({ runs, run, onPick }: { runs: Run[]; run: Run; onPick: (id: string) => void }) {
  return (
    <label className="flex items-center gap-2">
      <span className="text-quiet">Run</span>
      <select
        value={run.id}
        onChange={(event) => onPick(event.target.value)}
        className="min-h-10 rounded-md border border-line bg-white px-2"
      >
        {runs.map((item) => (
          <option key={item.id} value={item.id}>
            {item.city_run_id}
            {item.is_test ? ' (test)' : ''}
          </option>
        ))}
      </select>
    </label>
  )
}

export function Shell({ me }: { me: Me }) {
  const [pickedRun, setPickedRun] = useState<string>()
  const runs = useRuns()
  const signOut = useSignOut()
  const home = homeOf(me)
  const { pathname } = useLocation()
  const run = runs.data?.find((item) => item.id === pickedRun) ?? runs.data?.[0]

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <aside className="sky lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
        <div className="flex items-center justify-between gap-3 px-5 pt-5">
          <img src="/favicon.png" alt="" className="size-11 shrink-0 rounded-[20%] ring-1 ring-white/30" />
          <div className="min-w-0 flex-1">
            <p className="text-xl font-bold">CiverBank</p>
            <p className="truncate text-white/75">{me.bank ? BANK_NAMES[me.bank] : 'Admin panel'}</p>
          </div>
          <button type="button" onClick={() => signOut.mutate(undefined)} className="min-h-10 underline lg:hidden">
            Sign out
          </button>
        </div>
        <nav aria-label="Pages" className="flex flex-wrap gap-1 p-3 lg:mt-4 lg:flex-col">
          {PAGES[home].map(([path, text]) => (
            <NavLink
              key={path}
              to={`${home}/${path}`}
              className={({ isActive }) =>
                `shrink-0 rounded-md px-3 py-2.5 font-medium ${isActive ? 'bg-linear-to-r from-sun to-coral text-dusk' : 'hover:bg-white/10'}`
              }
            >
              {text}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto hidden p-5 lg:block">
          <p className="truncate">{me.name}</p>
          <button type="button" onClick={() => signOut.mutate(undefined)} className="mt-1 min-h-10 underline">
            Sign out
          </button>
        </div>
      </aside>

      <div className="min-w-0">
        {usesSampleData && (
          <p className="bg-free/10 px-5 py-2 text-free lg:px-8">Sample data. Nothing here comes from a real run.</p>
        )}
        <div className="flex min-h-16 flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line px-5 py-3 lg:px-8">
          {run && runs.data ? (
            <>
              <CityClock run={run} />
              <RunPicker runs={runs.data} run={run} onPick={setPickedRun} />
            </>
          ) : runs.isError ? (
            <>
              <Problem error={runs.error} />
              <Button onClick={() => runs.refetch()}>Try again</Button>
            </>
          ) : (
            <p className="text-quiet">{runs.data ? 'No run has started yet' : 'Loading…'}</p>
          )}
        </div>
        <main className="max-w-6xl px-5 py-8 lg:px-8">
          <ErrorBoundary key={pathname}>
            <Outlet context={{ me, run, home } satisfies Portal} />
          </ErrorBoundary>
        </main>
      </div>
    </div>
  )
}
