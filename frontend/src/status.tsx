import { useQuery } from '@tanstack/react-query'
import { api, REFRESH_MS, type Check, type Monitor, type MonitorState, type Overview } from './api'
import { describe, localTime } from './format'

export const states: Record<MonitorState, { icon: string; label: string; color: string }> = {
  up: { icon: '●', label: 'Up', color: 'text-green-800' },
  down: { icon: '✕', label: 'Down', color: 'text-red-800' },
  not_checked: { icon: '!', label: 'Not checked', color: 'text-amber-800' },
  waiting: { icon: '○', label: 'Waiting for first check', color: 'text-slate-700' },
  paused: { icon: '❚❚', label: 'Paused', color: 'text-slate-700' },
}

const outcomeStates = { UP: 'up', DOWN: 'down', ERROR: 'not_checked' } as const

export function stateOf({ enabled, last_check }: Monitor): MonitorState {
  if (!enabled) return 'paused'
  return last_check ? outcomeStates[last_check.outcome] : 'waiting'
}

export function StateLabel({ state }: { state: MonitorState }) {
  const { icon, label, color } = states[state]
  return (
    <span className={`font-medium whitespace-nowrap ${color}`}>
      <span aria-hidden="true">{icon}</span> {label}
    </span>
  )
}

export function useOverview() {
  return useQuery({
    queryKey: ['overview'],
    queryFn: () => api<Overview>('GET', '/overview'),
    refetchInterval: REFRESH_MS,
  })
}

export function MonitorStatus({ monitor }: { monitor: Monitor }) {
  const stale = useOverview().data?.worker_healthy === false
  const state = stateOf(monitor)
  return (
    <>
      <StateLabel state={state} />
      {stale && monitor.enabled && monitor.last_check && ' (last known)'}
    </>
  )
}

export const OutcomeLabel = ({ check }: { check: Check }) => (
  <StateLabel state={outcomeStates[check.outcome]} />
)

export const checkDetails = (check: Check) =>
  check.http_status === null
    ? describe(check)
    : `${describe(check)} in ${check.duration_ms.toLocaleString()} ms`

export function WorkerWarning() {
  const { data } = useOverview()
  if (data?.worker_healthy !== false) return null
  return (
    <p role="alert" className="mb-6 rounded border border-amber-400 bg-amber-50 p-3 text-amber-950">
      <strong>Checks are not running.</strong> The states shown may be out of date.{' '}
      {data.worker_last_seen_at ? (
        <>The worker was last seen {localTime(data.worker_last_seen_at)}.</>
      ) : (
        'The worker has never started.'
      )}
    </p>
  )
}
