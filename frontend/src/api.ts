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
}

export type Monitor = MonitorInput & { id: number; enabled: boolean }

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
