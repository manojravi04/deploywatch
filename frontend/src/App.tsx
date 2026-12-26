import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { NavLink, Outlet, Route, Routes } from 'react-router'
import { Alerts } from './Alerts'
import { api, ApiError } from './api'
import { IncidentsPage } from './IncidentsPage'
import { Login } from './Login'
import { MonitorPage } from './MonitorPage'
import { Monitors } from './Monitors'
import { OverviewPage } from './OverviewPage'
import { WorkerWarning } from './status'
import { StatusPage } from './StatusPage'
import { Button, ErrorMessage, focus, PageTitle, TextLink } from './ui'

async function isLoggedIn() {
  try {
    await api('GET', '/session')
    return true
  } catch (error) {
    if (error instanceof ApiError && error.code === 'not_authenticated') return false
    throw error
  }
}

const pages = [
  { to: '/', label: 'Overview' },
  { to: '/monitors', label: 'Monitors' },
  { to: '/incidents', label: 'Incidents' },
]

function Layout() {
  const client = useQueryClient()
  const logout = useMutation({
    mutationFn: () => api('DELETE', '/session'),
    onSuccess: () => {
      client.setQueryData(['session'], false)
      client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'session' })
    },
  })

  return (
    <div className="mx-auto max-w-7xl text-slate-900 md:flex">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-slate-300 p-4 md:min-h-screen md:w-52 md:shrink-0 md:flex-col md:items-stretch md:border-r md:border-b-0 md:p-6">
        <p className="text-xl font-semibold md:mb-4">DeployWatch</p>
        <nav aria-label="Main" className="order-last flex w-full gap-1 md:order-none md:flex-col">
          {pages.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={`rounded px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-100 aria-[current=page]:bg-blue-50 aria-[current=page]:text-blue-900 ${focus}`}
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <TextLink to="/status">Public status page</TextLink>
        <div className="ml-auto md:mt-4 md:ml-0">
          <Button onClick={() => logout.mutate()} disabled={logout.isPending}>
            Log out
          </Button>
        </div>
      </header>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        <ErrorMessage error={logout.error} />
        <WorkerWarning />
        <Alerts />
        <Outlet />
      </main>
    </div>
  )
}

function NotFound() {
  return (
    <>
      <PageTitle>Page not found</PageTitle>
      <TextLink to="/">Go to the overview</TextLink>
    </>
  )
}

export function App() {
  return (
    <Routes>
      <Route path="status" element={<StatusPage />} />
      <Route path="*" element={<AdminApp />} />
    </Routes>
  )
}

function AdminApp() {
  const session = useQuery({ queryKey: ['session'], queryFn: isLoggedIn })

  if (session.data) {
    return (
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<OverviewPage />} />
          <Route path="monitors" element={<Monitors />} />
          <Route path="monitors/:id" element={<MonitorPage />} />
          <Route path="incidents" element={<IncidentsPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    )
  }
  return (
    <main className="mx-auto max-w-md p-8 text-slate-900">
      <PageTitle>Log in</PageTitle>
      <ErrorMessage error={session.error} />
      {session.isError && <Button onClick={() => session.refetch()}>Try again</Button>}
      {session.isPending && <p role="status">Loading…</p>}
      {session.data === false && <Login />}
    </main>
  )
}
