import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { api, REFRESH_MS, type Monitor, type MonitorState, type Page } from './api'
import { localTime } from './format'
import { MonitorForm } from './MonitorForm'
import { checkDetails, MonitorStatus, stateOf, states } from './status'
import { Button, ErrorMessage, Field, inputStyle, PageTitle, Table, TextLink } from './ui'

export function Monitors() {
  const client = useQueryClient()
  const [editing, setEditing] = useState<Monitor | 'new' | null>(null)
  const monitors = useQuery({
    queryKey: ['monitors', 'list'],
    // shortcut: shows and filters the first 100 monitors, move both to the API when someone needs more.
    queryFn: () => api<Page<Monitor>>('GET', '/monitors?limit=100'),
    refetchInterval: REFRESH_MS,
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
  const all = monitors.data?.items

  // Kept in the address, so the overview can link to a filtered list.
  const [params, setParams] = useSearchParams()
  const search = params.get('search') ?? ''
  const state = params.get('state') ?? ''
  const setFilter = (name: string, value: string) =>
    setParams(
      (current) => {
        if (value) current.set(name, value)
        else current.delete(name)
        return current
      },
      { replace: true },
    )
  const items = all?.filter(
    (monitor) =>
      (!state || stateOf(monitor) === state) &&
      `${monitor.name} ${monitor.url}`.toLowerCase().includes(search.toLowerCase()),
  )

  return (
    <>
      <div className="flex items-center justify-between">
        <PageTitle>Monitors</PageTitle>
        <Button primary onClick={() => setEditing('new')}>
          Add monitor
        </Button>
      </div>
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
      {all?.length === 0 && <p className="mt-6">No monitors yet. Add your first one.</p>}
      {all && all.length > 0 && (
        <search className="mt-4 flex flex-wrap gap-4">
          <Field
            label="Search"
            type="search"
            required={false}
            value={search}
            onChange={(event) => setFilter('search', event.target.value)}
          />
          <label className="block text-sm font-medium text-slate-800">
            State
            <select
              className={inputStyle}
              value={state}
              onChange={(event) => setFilter('state', event.target.value)}
            >
              <option value="">All</option>
              {(Object.keys(states) as MonitorState[]).map((key) => (
                <option key={key} value={key}>
                  {states[key].label}
                </option>
              ))}
            </select>
          </label>
        </search>
      )}
      {all && all.length > 0 && items?.length === 0 && (
        <p className="mt-6">No monitors match these filters.</p>
      )}

      {items && items.length > 0 && (
        <Table label="Monitor list" headings={['Name', 'URL', 'State', 'Last check', 'Interval', 'Actions']}>
              {items.map((monitor) => (
                <tr key={monitor.id} className="border-b border-slate-200">
                  <th scope="row" className="p-2 font-medium">
                    <TextLink to={`/monitors/${monitor.id}`}>{monitor.name}</TextLink>
                  </th>
                  <td className="min-w-48 p-2 break-all">{monitor.url}</td>
                  <td className="p-2 whitespace-nowrap">
                    <MonitorStatus monitor={monitor} />
                  </td>
                  <td className="p-2 whitespace-nowrap">
                    {monitor.last_check ? (
                      <>
                        {checkDetails(monitor.last_check)}
                        <br />
                        <span className="text-slate-600">
                          {localTime(monitor.last_check.checked_at)}
                        </span>
                      </>
                    ) : (
                      '–'
                    )}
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
        </Table>
      )}
      {monitors.data && monitors.data.total > monitors.data.items.length && (
        <p className="mt-2 text-sm">
          Showing the first {monitors.data.items.length} of {monitors.data.total} monitors.
        </p>
      )}
    </>
  )
}
