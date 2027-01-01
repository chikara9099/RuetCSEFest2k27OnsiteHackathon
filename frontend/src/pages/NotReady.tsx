import { Button, Problem } from '@/components/ui'
import { ApiError } from '@/lib/api'
import { useHealth } from '@/lib/queries'

/** Shown when we can't even ask who is signed in. It says whether the backend is down or only unfinished. */
export function NotReady({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const routeIsMissing = error instanceof ApiError && error.status === 404
  const health = useHealth(true).data
  return (
    <main className="mx-auto max-w-xl space-y-4 p-8">
      <h1 className="text-3xl font-bold">Golden Hour</h1>
      {health && routeIsMissing ? (
        <p>The service is running, but its portal is not connected yet. Nobody can sign in until it is.</p>
      ) : health ? (
        <Problem error={error} />
      ) : (
        <p>The service does not answer. This page tries again by itself.</p>
      )}
      {health && (
        <p className="text-quiet">
          Version {health.commit}, {health.brain} Brain.
        </p>
      )}
      <Button onClick={onRetry}>Try again</Button>
    </main>
  )
}
