import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Monitor } from './api'
import { MonitorForm } from './MonitorForm'
import { Button, ErrorMessage } from './ui'

export function Monitors() {
  const client = useQueryClient()
  const [editing, setEditing] = useState<Monitor | 'new' | null>(null)
  const monitors = useQuery({
    queryKey: ['monitors'],
    // shortcut: shows the first 100 monitors, add paging when someone needs more.
    queryFn: () => api<{ items: Monitor[]; total: number }>('GET', '/monitors?limit=100'),
  })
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
      <p className="mt-2 text-sm text-slate-700">
        Checks are not running yet. For now you can only set up what will be monitored.
      </p>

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
                {['Name', 'URL', 'State', 'Interval', 'Actions'].map((heading) => (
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
                    {monitor.enabled ? '● Enabled' : '❚❚ Paused'}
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
