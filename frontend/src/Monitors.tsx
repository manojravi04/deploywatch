import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Check, type Monitor, type Overview } from './api'
import { MonitorForm } from './MonitorForm'
import { Button, ErrorMessage } from './ui'

const REFRESH_MS = 5000

const reasons: Record<string, string> = {
  timeout: 'No response in time',
  dns_error: 'Host name not found',
  connection_failed: 'Could not connect',
  tls_error: 'Certificate or TLS problem',
  invalid_response: 'Not a valid HTTP response',
  blocked_target: 'Private address, not allowed',
}

const outcomes = {
  UP: { text: '● Up', color: 'text-green-800' },
  DOWN: { text: '✕ Down', color: 'text-red-800' },
  ERROR: { text: '! Not checked', color: 'text-amber-800' },
}

const localTime = (iso: string) => <time dateTime={iso}>{new Date(iso).toLocaleString()}</time>

function State({ monitor, stale }: { monitor: Monitor; stale: boolean }) {
  if (!monitor.enabled) return '❚❚ Paused'
  if (!monitor.last_check) return '○ Waiting for first check'
  const { text, color } = outcomes[monitor.last_check.outcome]
  return (
    <span className={`font-medium ${color}`}>
      {text}
      {stale && ' (last known)'}
    </span>
  )
}

function LastCheck({ check }: { check: Check | null }) {
  if (!check) return '–'
  const { error_code, http_status, duration_ms, checked_at } = check
  return (
    <>
      {http_status ? `HTTP ${http_status} in ${duration_ms} ms` : reasons[error_code ?? '']}
      <br />
      <span className="text-slate-600">{localTime(checked_at)}</span>
    </>
  )
}

export function Monitors() {
  const client = useQueryClient()
  const [editing, setEditing] = useState<Monitor | 'new' | null>(null)
  const monitors = useQuery({
    queryKey: ['monitors'],
    // shortcut: shows the first 100 monitors, add paging when someone needs more.
    queryFn: () => api<{ items: Monitor[]; total: number }>('GET', '/monitors?limit=100'),
    refetchInterval: REFRESH_MS,
  })
  const { data: overview } = useQuery({
    queryKey: ['overview'],
    queryFn: () => api<Overview>('GET', '/overview'),
    refetchInterval: REFRESH_MS,
  })
  const stale = overview?.worker_healthy === false
  const refresh = () => client.invalidateQueries({ queryKey: ['monitors'] })
  const toggle = useMutation({
    mutationFn: ({ id, enabled }: Monitor) =>
      api('PATCH', `/monitors/${id}`, { enabled: !enabled }),
    onSettled: refresh,
  })
  const remove = useMutation({
    mutationFn: ({ id }: Monitor) => api('DELETE', `/monitors/${id}`),
    onSettled: refresh,
  })
  const items = monitors.data?.items

  return (
    <section className="mt-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold">Monitors</h2>
        <Button primary onClick={() => setEditing('new')}>
          Add monitor
        </Button>
      </div>
      {stale && (
        <p role="alert" className="my-3 rounded border border-amber-400 bg-amber-50 p-3 text-amber-950">
          <strong>Checks are not running.</strong> The states below may be out of date.{' '}
          {overview.worker_last_seen_at ? (
            <>The worker was last seen {localTime(overview.worker_last_seen_at)}.</>
          ) : (
            'The worker has never started.'
          )}
        </p>
      )}

      {editing && (
        <MonitorForm
          key={editing === 'new' ? 'new' : editing.id}
          monitor={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
      <ErrorMessage error={toggle.error ?? remove.error} />
      <ErrorMessage error={monitors.error} />
      {monitors.isError && <Button onClick={() => monitors.refetch()}>Try again</Button>}
      {monitors.isPending && <p role="status">Loading monitors…</p>}
      {items?.length === 0 && <p className="mt-6">No monitors yet. Add your first one.</p>}

      {items && items.length > 0 && (
        // Focusable so keyboard users can scroll it on narrow screens.
        <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Monitor list">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-400">
              <tr>
                {['Name', 'URL', 'State', 'Last check', 'Interval', 'Actions'].map((heading) => (
                  <th key={heading} scope="col" className="p-2">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.map((monitor) => (
                <tr key={monitor.id} className="border-b border-slate-200">
                  <th scope="row" className="p-2 font-medium">
                    {monitor.name}
                  </th>
                  <td className="min-w-48 p-2 break-all">{monitor.url}</td>
                  <td className="p-2 whitespace-nowrap">
                    <State monitor={monitor} stale={stale} />
                  </td>
                  <td className="p-2 whitespace-nowrap">
                    <LastCheck check={monitor.last_check} />
                  </td>
                  <td className="p-2 whitespace-nowrap">{monitor.interval_seconds} s</td>
                  <td className="flex gap-2 p-2">
                    <Button
                      aria-label={`${monitor.enabled ? 'Pause' : 'Resume'} ${monitor.name}`}
                      disabled={toggle.isPending}
                      onClick={() => toggle.mutate(monitor)}
                    >
                      {monitor.enabled ? 'Pause' : 'Resume'}
                    </Button>
                    <Button
                      aria-label={`Edit ${monitor.name}`}
                      onClick={() => setEditing(monitor)}
                    >
                      Edit
                    </Button>
                    <Button
                      aria-label={`Delete ${monitor.name}`}
                      disabled={remove.isPending}
                      onClick={() => {
                        if (
                          confirm(
                            `Permanently delete "${monitor.name}" and all its history? To keep it, pause it instead.`,
                          )
                        ) {
                          setEditing(null)
                          remove.mutate(monitor)
                        }
                      }}
                    >
                      Delete
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {monitors.data && monitors.data.total > monitors.data.items.length && (
        <p className="mt-2 text-sm">
          Showing the first {monitors.data.items.length} of {monitors.data.total} monitors.
        </p>
      )}
    </section>
  )
}
