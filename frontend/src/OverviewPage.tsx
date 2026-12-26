import { Link } from 'react-router'
import type { MonitorState, Overview } from './api'
import { IncidentTable } from './IncidentTable'
import { StateLabel, states, useOverview } from './status'
import { ErrorMessage, focus, PageTitle, TextLink } from './ui'

function headline({ monitors, worker_healthy }: Overview) {
  if (!worker_healthy) return 'Current state unknown: checks are not running'
  if (monitors.down > 0) return `${monitors.down} ${monitors.down === 1 ? 'service is' : 'services are'} down`
  if (monitors.not_checked > 0) return 'Some services could not be checked'
  if (monitors.up > 0) return 'All checked services are up'
  return 'No results yet'
}

export function OverviewPage() {
  const { data, error } = useOverview()
  const total = data && Object.values(data.monitors).reduce((sum, count) => sum + count, 0)

  return (
    <>
      <PageTitle>Overview</PageTitle>
      <ErrorMessage error={error} />
      {!data && !error && <p className="mt-4">Loading overview…</p>}
      {data && total === 0 && (
        <p className="mt-4">
          Nothing is monitored yet. <TextLink to="/monitors">Add your first monitor</TextLink>.
        </p>
      )}
      {data && total !== 0 && (
        <>
          <p className="mt-4 text-lg font-medium">{headline(data)}</p>
          <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {(Object.keys(states) as MonitorState[]).map((state) => (
              <li key={state}>
                <Link
                  to={`/monitors?state=${state}`}
                  className={`flex h-full flex-col justify-between rounded border border-slate-300 p-3 hover:bg-slate-50 ${focus}`}
                >
                  <span className="text-sm">
                    <StateLabel state={state} />
                  </span>{' '}
                  <span className="mt-1 text-3xl font-semibold">{data.monitors[state]}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
      <h2 className="mt-10 text-xl font-semibold">Recent incidents</h2>
      <IncidentTable path="/incidents" size={5} empty="No incidents recorded." />
    </>
  )
}
