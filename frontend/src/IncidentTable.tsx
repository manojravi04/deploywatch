import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, REFRESH_MS, type Incident, type Page } from './api'
import { describe, duration, localTime } from './format'
import { ErrorMessage, Pager, Table, TextLink } from './ui'

type Props = { path: string; filter?: string; empty: string; size?: number }

export function IncidentTable({ path, filter = '', empty, size = 20 }: Props) {
  const [offset, setOffset] = useState(0)
  const url = `${path}?limit=${size}&offset=${offset}${filter}`
  const { data, error } = useQuery({
    queryKey: ['incidents', url],
    queryFn: () => api<Page<Incident>>('GET', url),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  })
  if (error) return <ErrorMessage error={error} />
  if (!data) return <p className="mt-4">Loading incidents…</p>
  if (data.total === 0) return <p className="mt-4">{empty}</p>

  return (
    <>
      <Table label="Incidents" headings={['Monitor', 'State', 'Cause', 'Started', 'Ended', 'Duration']}>
        {data.items.map((incident) => (
          <tr key={incident.id} className="border-b border-slate-200">
            <th scope="row" className="p-2 font-medium">
              <TextLink to={`/monitors/${incident.monitor_id}`}>{incident.monitor_name}</TextLink>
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
              {incident.resolved_at ? localTime(incident.resolved_at) : '–'}
            </td>
            <td className="p-2 whitespace-nowrap">
              {incident.resolved_at
                ? duration(incident.opened_at, incident.resolved_at)
                : 'Ongoing'}
            </td>
          </tr>
        ))}
      </Table>
      <Pager
        label="Incident pages"
        offset={offset}
        size={size}
        total={data.total}
        onChange={setOffset}
      />
    </>
  )
}
