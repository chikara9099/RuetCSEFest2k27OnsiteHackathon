import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from '@/App'
import { ApiError } from '@/lib/api'
import '@/index.css'

// Polling every 2 seconds keeps the pages live and survives a backend restart.
// A refusal is an answer, so only a server that does not answer is asked again.
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchInterval: 2000,
      retry: (failures, error) => failures < 2 && !(error instanceof ApiError && error.status < 500),
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
