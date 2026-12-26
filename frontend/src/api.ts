import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'

export type MonitorInput = {
  name: string
  url: string
  interval_seconds: number
  timeout_ms: number
  expected_status_min: number
  expected_status_max: number
  consecutive_failures_to_open: number
  consecutive_successes_to_close: number
  public: boolean
}

export type Check = {
  checked_at: string
  outcome: 'UP' | 'DOWN' | 'ERROR'
  http_status: number | null
  duration_ms: number
  error_code: string | null
}

export type Monitor = MonitorInput & {
  id: number
  enabled: boolean
  last_check: Check | null
}

export type Incident = {
  id: number
  monitor_id: number
  monitor_name: string
  opened_at: string
  resolved_at: string | null
  http_status: number | null
  error_code: string | null
}

export type Alert = {
  id: number
  kind: 'OPENED' | 'RESOLVED'
  webhook_status: 'PENDING' | 'SENT' | 'FAILED' | null
  incident: Incident
}

export type Page<T> = { items: T[]; total: number }

export type HistoryWindow = '1h' | '24h' | '7d'

export type History = {
  start: string
  end: string
  bucket_seconds: number
  up: number
  down: number
  not_checked: number
  availability: number | null
  buckets: {
    start: string
    up: number
    down: number
    not_checked: number
    median_ms: number | null
  }[]
}

export type MonitorState = 'up' | 'down' | 'not_checked' | 'waiting' | 'paused'

export const REFRESH_MS = 5000

export type Overview = {
  worker_healthy: boolean
  worker_last_seen_at: string | null
  monitors: Record<MonitorState, number>
  open_incidents: number
}

export type PublicStatus = {
  worker_healthy: boolean
  monitors: { name: string; state: MonitorState; up: number; down: number }[]
  incidents: { monitor_name: string; opened_at: string; resolved_at: string | null }[]
}

export class ApiError extends Error {
  code: string

  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

export async function api<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  let data
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    data = response.status === 204 ? undefined : await response.json()
  } catch {
    // Network failure, or a non-JSON error from the proxy when the API is down.
    throw new ApiError('api_unavailable', 'The API is unreachable.')
  }
  if (!response.ok) {
    const { code, message, fields } = data.error
    const details = fields?.map((f: { field: string; message: string }) =>
      f.field ? `${f.field}: ${f.message}` : f.message,
    )
    throw new ApiError(code, details ? details.join(' ') : message)
  }
  return data
}

export function createQueryClient() {
  // An expired login can surface in any request; each one leads back to the login page.
  const onError = (error: Error) => {
    if (error instanceof ApiError && error.code === 'not_authenticated') {
      client.setQueryData(['session'], false)
    }
  }
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: { queries: { retry: false } },
  })
  return client
}
