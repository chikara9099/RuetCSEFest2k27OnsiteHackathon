import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'

type Health = { status: string; commit: string; brain: string }

/** TODO(C): replace with sign in. Until then it shows that the page reaches the backend. */
export function Home() {
  const health = useQuery({ queryKey: ['health'], queryFn: () => api<Health>('/health') })
  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">Golden Hour</h1>
      <p className="mt-2">
        {health.data
          ? `Backend is running. Version ${health.data.commit}, ${health.data.brain} Brain.`
          : health.isError
            ? 'The backend does not answer.'
            : 'Checking the backend…'}
      </p>
    </main>
  )
}
