/**
 * The only place that calls the backend. Sessions travel in a cookie.
 *
 * `npm run dev` uses the sample backend in lib/mock until the real routes exist. A production build never does,
 * unless VITE_MOCK=1 is set on purpose. VITE_MOCK=0 points the dev server at the real backend.
 */
export const usesSampleData: boolean = import.meta.env.VITE_MOCK
  ? import.meta.env.VITE_MOCK === '1'
  : import.meta.env.DEV

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  if (usesSampleData) {
    const { answer } = await import('@/lib/mock/server')
    return answer(path, init)
  }
  return fetch(path, {
    credentials: 'same-origin',
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
}

/** FastAPI puts a sentence in `detail`, or a list of problems when a field is wrong. */
async function readProblem(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null)
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') return detail[0].msg
  return `The server could not do this (${response.status}). Try again in a moment.`
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init)
  if (!response.ok) throw new ApiError(response.status, await readProblem(response))
  return (response.status === 204 ? undefined : await response.json()) as T
}

export function sendJson<T>(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<T> {
  return api<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
}
