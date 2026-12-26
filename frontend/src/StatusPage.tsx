import { useQuery } from '@tanstack/react-query'
import { api, type PublicStatus } from './api'
import { availability, duration, localTime } from './format'
import { StateLabel } from './status'
import { ErrorMessage, PageTitle, Table } from './ui'

function headline({ worker_healthy, monitors }: PublicStatus) {
  if (!worker_healthy) return 'Current state unknown: checks are not running'
  if (monitors.some(({ state }) => state === 'down')) return 'Some services are down'
  if (monitors.every(({ state }) => state === 'up')) return 'All services are up'
  return 'Some services are not being checked'
}

export function StatusPage() {
  const { data, error } = useQuery({
    queryKey: ['status'],
    queryFn: () => api<PublicStatus>('GET', '/status'),
    refetchInterval: 15_000,
  })

  return (
    <main className="mx-auto max-w-4xl p-4 text-slate-900 sm:p-8">
      <PageTitle>Service status</PageTitle>
      <ErrorMessage error={error} />
      {!data && !error && <p className="mt-4">Loading status…</p>}
      {data?.monitors.length === 0 && <p className="mt-4">No services are published here.</p>}
      {data && data.monitors.length > 0 && (
        <>
          <p className="mt-4 text-lg font-medium">{headline(data)}</p>
          <Table label="Services" headings={['Service', 'State', 'Last 7 days']}>
            {data.monitors.map((monitor, index) => (
              <tr key={index} className="border-b border-slate-200">
                <th scope="row" className="p-2 font-medium">
                  {monitor.name}
                </th>
                <td className="p-2">
                  <StateLabel state={monitor.state} />
                  {!data.worker_healthy && ' (last known)'}
                </td>
                <td className="p-2">{availability(monitor)}</td>
              </tr>
            ))}
          </Table>
          <h2 className="mt-10 text-xl font-semibold">Incidents in the last 7 days</h2>
          {data.incidents.length === 0 && <p className="mt-4">No incidents.</p>}
          {data.incidents.length > 0 && (
            <Table label="Incidents" headings={['Service', 'Started', 'Duration']}>
              {data.incidents.map((incident, index) => (
                <tr key={index} className="border-b border-slate-200">
                  <th scope="row" className="p-2 font-medium">
                    {incident.monitor_name}
                  </th>
                  <td className="p-2 whitespace-nowrap">{localTime(incident.opened_at)}</td>
                  <td className="p-2 whitespace-nowrap">
                    {incident.resolved_at
                      ? duration(incident.opened_at, incident.resolved_at)
                      : 'Ongoing'}
                  </td>
                </tr>
              ))}
            </Table>
          )}
          <p className="mt-6 text-sm text-slate-700">
            Based on regular checks, so short failures between two checks are not included.
          </p>
        </>
      )}
    </main>
  )
}
