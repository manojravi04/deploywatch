import { useQuery } from '@tanstack/react-query'

const states = {
  checking: { icon: '…', text: 'Checking system status', color: 'text-slate-700' },
  ready: { icon: '✓', text: 'API and database are reachable', color: 'text-green-800' },
  database_unavailable: {
    icon: '✕',
    text: 'API is up, but the database is unreachable',
    color: 'text-red-800',
  },
  api_unavailable: { icon: '✕', text: 'API is unreachable', color: 'text-red-800' },
}

async function getReadiness(): Promise<keyof typeof states> {
  try {
    const response = await fetch('/api/v1/health/ready')
    if (response.ok) return 'ready'
    const body = await response.json()
    return body.error.code === 'database_unavailable' ? 'database_unavailable' : 'api_unavailable'
  } catch {
    // Network failure, or a non-JSON error from the proxy when the API is down.
    return 'api_unavailable'
  }
}

export function App() {
  const { data = 'checking' } = useQuery({
    queryKey: ['readiness'],
    queryFn: getReadiness,
    refetchInterval: 5000,
  })
  const { icon, text, color } = states[data]

  return (
    <main className="mx-auto max-w-2xl p-8">
      <h1 className="text-3xl font-semibold text-slate-900">DeployWatch</h1>
      <p role="status" className={`mt-4 ${color}`}>
        <span aria-hidden="true">{icon}</span> {text}
      </p>
    </main>
  )
}
