import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, REFRESH_MS, type Alert, type Page } from './api'
import { describe } from './format'
import { Button, ErrorMessage } from './ui'

export function Alerts() {
  const client = useQueryClient()
  const { data } = useQuery({
    queryKey: ['alerts'],
    queryFn: () => api<Page<Alert>>('GET', '/alerts?limit=100'),
    refetchInterval: REFRESH_MS,
  })
  const markRead = useMutation({
    mutationFn: (up_to_id: number) => api('POST', '/alerts/read', { up_to_id }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['alerts'] }),
  })
  const alerts = data?.items ?? []

  return (
    // Always present, so screen readers announce alerts that arrive later.
    <div role="status">
      {alerts.length > 0 && (
        <section
          aria-label="New alerts"
          className="mb-6 flex items-start justify-between gap-4 rounded border border-slate-400 p-4"
        >
          <div>
            <h2 className="font-semibold">New alerts ({data?.total})</h2>
            <ul className="mt-1 max-h-40 overflow-y-auto text-sm">
              {alerts.map(({ id, kind, webhook_status, incident }) => (
                <li key={id}>
                  {kind === 'OPENED'
                    ? `${incident.monitor_name} is down: ${describe(incident)}`
                    : `${incident.monitor_name} has recovered`}
                  {webhook_status === 'FAILED' && ' (webhook not delivered)'}
                </li>
              ))}
            </ul>
            <ErrorMessage error={markRead.error} />
          </div>
          <Button disabled={markRead.isPending} onClick={() => markRead.mutate(alerts[0].id)}>
            Mark as read
          </Button>
        </section>
      )}
    </div>
  )
}
