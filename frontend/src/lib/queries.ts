import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, sendJson } from '@/lib/api'
import type {
  ActivityItem,
  BankDocument,
  BankRow,
  CaseDetail,
  CaseRow,
  Correction,
  Costs,
  DocumentRow,
  Freeze,
  Health,
  Me,
  Notice,
  NoticeInput,
  Overview,
  Run,
} from '@/lib/types'

function useRunQuery<T>(name: string, path: string, runId: string | undefined) {
  return useQuery({
    queryKey: [name, runId],
    queryFn: () => api<T>(`${path}?run_id=${encodeURIComponent(runId ?? '')}`),
    enabled: runId !== undefined,
  })
}

/** Null means nobody is signed in. It is polled, so a suspension closes the page within seconds. */
async function readMe(): Promise<Me | null> {
  try {
    return await api<Me>('/api/auth/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}
export const useMe = () => useQuery({ queryKey: ['me'], queryFn: readMe })
/** The only route that works without signing in. It tells a stopped backend from one that is not finished. */
export const useHealth = (enabled: boolean) =>
  useQuery({ queryKey: ['health'], queryFn: () => api<Health>('/health'), enabled })
export const useRuns = () => useQuery({ queryKey: ['runs'], queryFn: () => api<Run[]>('/api/runs') })

export const useCases = (runId?: string) => useRunQuery<CaseRow[]>('cases', '/api/cases', runId)
export const useFreezes = (runId?: string) => useRunQuery<Freeze[]>('freezes', '/api/freezes', runId)
export const useOverview = (runId?: string) => useRunQuery<Overview>('overview', '/api/admin/overview', runId)
export const useActivity = (runId?: string) => useRunQuery<ActivityItem[]>('activity', '/api/admin/activity', runId)
export const useCosts = (runId?: string) => useRunQuery<Costs>('costs', '/api/admin/costs', runId)
export const useBanks = (runId?: string) => useRunQuery<BankRow[]>('banks', '/api/admin/banks', runId)

export const useCorrections = () =>
  useQuery({ queryKey: ['corrections'], queryFn: () => api<Correction[]>('/api/admin/corrections') })

export const useCase = (id: string) =>
  useQuery({ queryKey: ['case', id], queryFn: () => api<CaseDetail>(`/api/cases/${encodeURIComponent(id)}`) })

// The library does not change during a run, so it is not polled.
export const useDocuments = () =>
  useQuery({ queryKey: ['documents'], queryFn: () => api<DocumentRow[]>('/api/documents'), refetchInterval: false })
export const useDocument = (id: string) =>
  useQuery({
    queryKey: ['documents', id],
    queryFn: () => api<BankDocument>(`/api/documents/${encodeURIComponent(id)}`),
    refetchInterval: false,
  })

export const useNotices = () => useQuery({ queryKey: ['notices'], queryFn: () => api<Notice[]>('/api/notices') })

/** After any change, everything on screen is read again. */
function useChange<Input, Output = void>(change: (input: Input) => Promise<Output>) {
  const queryClient = useQueryClient()
  return useMutation({ mutationFn: change, onSuccess: () => queryClient.invalidateQueries() })
}

export type Credentials = { email: string; password: string }
export type SignUpInput = Credentials & { name: string; bank: string }

/** Another person may see other data, so nothing read before is kept. */
function useSession<Input>(change: (input: Input) => Promise<Me | null>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: change,
    onSuccess: (me) => {
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' })
      queryClient.setQueryData(['me'], me)
    },
  })
}
export const useSignIn = () => useSession((input: Credentials) => sendJson<Me>('POST', '/api/auth/sign-in', input))
export const useSignUp = () => useSession((input: SignUpInput) => sendJson<Me>('POST', '/api/auth/sign-up', input))
export const useSignOut = () =>
  useSession(async () => {
    await sendJson('POST', '/api/auth/sign-out')
    return null
  })

export const useSetBankAccess = () =>
  useChange((input: { bank: string; action: 'approve' | 'suspend' }) =>
    sendJson('POST', `/api/admin/banks/${input.bank}/${input.action}`),
  )
export const useSetLearning = () =>
  useChange((input: { id: string; learning: boolean }) =>
    sendJson('PUT', `/api/admin/corrections/${input.id}/learning`, { learning: input.learning }),
  )
export const useSaveNotice = () =>
  useChange(({ id, ...notice }: NoticeInput & { id?: string }) =>
    id ? sendJson('PUT', `/api/notices/${id}`, notice) : sendJson('POST', '/api/notices', notice),
  )
export const useRemoveNotice = () => useChange((id: string) => sendJson('DELETE', `/api/notices/${id}`))
export const useCorrectDecision = () =>
  useChange((input: { decisionId: string; reason: string }) =>
    sendJson('POST', `/api/decisions/${input.decisionId}/corrections`, { reason: input.reason }),
  )
