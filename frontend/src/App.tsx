import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from './api'
import { Alerts } from './Alerts'
import { Incidents } from './Incidents'
import { Login } from './Login'
import { Monitors } from './Monitors'
import { Button, ErrorMessage } from './ui'

async function isLoggedIn() {
  try {
    await api('GET', '/session')
    return true
  } catch (error) {
    if (error instanceof ApiError && error.code === 'not_authenticated') return false
    throw error
  }
}

export function App() {
  const client = useQueryClient()
  const session = useQuery({ queryKey: ['session'], queryFn: isLoggedIn })
  const logout = useMutation({
    mutationFn: () => api('DELETE', '/session'),
    onSuccess: () => {
      client.setQueryData(['session'], false)
      client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'session' })
    },
  })

  return (
    <main className="mx-auto max-w-5xl p-4 text-slate-900 sm:p-8">
      <header className="flex items-center justify-between">
        <h1 className="text-3xl font-semibold">DeployWatch</h1>
        {session.data && (
          <Button onClick={() => logout.mutate()} disabled={logout.isPending}>
            Log out
          </Button>
        )}
      </header>
      <ErrorMessage error={session.error ?? logout.error} />
      {session.isError && <Button onClick={() => session.refetch()}>Try again</Button>}
      {session.isPending && <p role="status">Loading…</p>}
      {session.data === false && <Login />}
      {session.data && (
        <>
          <Alerts />
          <Monitors />
          <Incidents />
        </>
      )}
    </main>
  )
}
