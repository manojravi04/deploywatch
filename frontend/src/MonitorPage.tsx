import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { lazy, Suspense, useState } from 'react'
import { useParams } from 'react-router'
import {
  api,
  REFRESH_MS,
  type Check,
  type History,
  type HistoryWindow,
  type Monitor,
  type Page,
} from './api'
import { availability, localTime } from './format'
import { IncidentTable } from './IncidentTable'
import { checkDetails, MonitorStatus, OutcomeLabel } from './status'
import { Button, ErrorMessage, Pager, PageTitle, Table, TextLink } from './ui'

// The chart library is most of the app's size, so only this page loads it.
const HistoryChart = lazy(() =>
  import('./HistoryChart').then((module) => ({ default: module.HistoryChart })),
)

const windows: Record<HistoryWindow, string> = {
  '1h': 'Last hour',
  '24h': 'Last 24 hours',
  '7d': 'Last 7 days',
}

function HistorySection({ path }: { path: string }) {
  const [selected, setSelected] = useState<HistoryWindow>('1h')
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: ['history', path, selected],
    queryFn: () => api<History>('GET', `${path}/history?window=${selected}`),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  })

  return (
    <section className="mt-8">
      <h2 className="text-xl font-semibold">Availability and response time</h2>
      <div role="group" aria-label="Time range" className="mt-3 flex flex-wrap gap-2">
        {(Object.keys(windows) as HistoryWindow[]).map((key) => (
          <Button key={key} aria-pressed={key === selected} onClick={() => setSelected(key)}>
            {windows[key]}
          </Button>
        ))}
      </div>
      <ErrorMessage error={error} />
      {data && (
        <div className={isPlaceholderData ? 'opacity-60' : ''}>
          <p className="mt-4">{availability(data)}</p>
          {data.up + data.down > 0 && (
            <Suspense fallback={<p className="mt-4 h-72">Loading chart…</p>}>
              <HistoryChart history={data} />
            </Suspense>
          )}
        </div>
      )}
    </section>
  )
}

const CHECKS_PER_PAGE = 10

function CheckHistory({ path }: { path: string }) {
  const [offset, setOffset] = useState(0)
  const url = `${path}/checks?limit=${CHECKS_PER_PAGE}&offset=${offset}`
  const { data, error } = useQuery({
    queryKey: ['checks', url],
    queryFn: () => api<Page<Check>>('GET', url),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  })

  return (
    <section className="mt-10">
      <h2 className="text-xl font-semibold">Checks</h2>
      <ErrorMessage error={error} />
      {data?.total === 0 && <p className="mt-4">No checks yet.</p>}
      {data && data.total > 0 && (
        <>
          <Table label="Checks" headings={['Time', 'Result', 'Details']}>
            {data.items.map((check) => (
              <tr key={check.checked_at} className="border-b border-slate-200">
                <td className="p-2 whitespace-nowrap">{localTime(check.checked_at)}</td>
                <td className="p-2">
                  <OutcomeLabel check={check} />
                </td>
                <td className="p-2">{checkDetails(check)}</td>
              </tr>
            ))}
          </Table>
          <Pager
            label="Check pages"
            offset={offset}
            size={CHECKS_PER_PAGE}
            total={data.total}
            onChange={setOffset}
          />
        </>
      )}
    </section>
  )
}

function MonitorDetails({ id }: { id: string }) {
  const path = `/monitors/${id}`
  const { data: monitor, error } = useQuery({
    queryKey: ['monitors', id],
    queryFn: () => api<Monitor>('GET', path),
    refetchInterval: REFRESH_MS,
  })
  if (error) {
    return (
      <>
        <PageTitle>Monitor</PageTitle>
        <ErrorMessage error={error} />
        <TextLink to="/monitors">Back to monitors</TextLink>
      </>
    )
  }
  if (!monitor) return <p role="status">Loading monitor…</p>

  const settings = [
    ['Checked every', `${monitor.interval_seconds} seconds`],
    ['Timeout', `${monitor.timeout_ms.toLocaleString()} ms`],
    ['Healthy status', `${monitor.expected_status_min}–${monitor.expected_status_max}`],
    ['Incident opens after', `${monitor.consecutive_failures_to_open} failures in a row`],
    ['Public status page', monitor.public ? 'Shown' : 'Not shown'],
    ['Resolves after', `${monitor.consecutive_successes_to_close} successes in a row`],
  ]
  return (
    <>
      <PageTitle>{monitor.name}</PageTitle>
      <p className="mt-1 break-all text-slate-700">{monitor.url}</p>
      <p className="mt-3">
        <MonitorStatus monitor={monitor} />
        {monitor.last_check && (
          <>
            {' '}
            – {checkDetails(monitor.last_check)}, {localTime(monitor.last_check.checked_at)}
          </>
        )}
      </p>
      <HistorySection path={path} />
      <section className="mt-10">
        <h2 className="text-xl font-semibold">Incidents</h2>
        <IncidentTable path={`${path}/incidents`} size={5} empty="No incidents recorded." />
      </section>
      <CheckHistory path={path} />
      <section className="mt-10">
        <h2 className="text-xl font-semibold">Settings</h2>
        <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
          {settings.map(([term, value]) => (
            <div key={term}>
              <dt className="text-slate-600">{term}</dt>
              <dd className="font-medium">{value}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  )
}

export function MonitorPage() {
  const { id = '' } = useParams()
  // The key resets paging and the time range when moving between monitors.
  return <MonitorDetails key={id} id={id} />
}
