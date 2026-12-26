import { useQuery } from '@tanstack/react-query'
import { api, REFRESH_MS, type Incident, type Page } from './api'
import { describe, duration, localTime } from './format'
import { ErrorMessage } from './ui'

export function Incidents() {
  const { data, error } = useQuery({
    queryKey: ['incidents'],
    queryFn: () => api<Page<Incident>>('GET', '/incidents?limit=20'),
    refetchInterval: REFRESH_MS,
  })

  return (
    <section className="mt-10">
      <h2 className="text-xl font-semibold">Recent incidents</h2>
      <ErrorMessage error={error} />
      {data?.items.length === 0 && <p className="mt-4">No incidents recorded.</p>}
      {data && data.items.length > 0 && (
        // Focusable so keyboard users can scroll it on narrow screens.
        <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Incident list">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-400">
              <tr>
                {['Monitor', 'State', 'Cause', 'Started', 'Duration'].map((heading) => (
                  <th key={heading} scope="col" className="p-2">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.items.map((incident) => (
                <tr key={incident.id} className="border-b border-slate-200">
                  <th scope="row" className="p-2 font-medium">
                    {incident.monitor_name}
                  </th>
                  <td className="p-2 font-medium whitespace-nowrap">
                    {incident.resolved_at ? (
                      <span className="text-green-800">✓ Resolved</span>
                    ) : (
                      <span className="text-red-800">✕ Open</span>
                    )}
                  </td>
                  <td className="p-2">{describe(incident)}</td>
                  <td className="p-2 whitespace-nowrap">{localTime(incident.opened_at)}</td>
                  <td className="p-2 whitespace-nowrap">
                    {incident.resolved_at
                      ? duration(incident.opened_at, incident.resolved_at)
                      : 'Ongoing'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > data.items.length && (
        <p className="mt-2 text-sm">
          Showing the latest {data.items.length} of {data.total} incidents.
        </p>
      )}
    </section>
  )
}
