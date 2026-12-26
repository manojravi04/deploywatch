import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, type Monitor, type MonitorInput } from './api'
import { Button, ErrorMessage, Field } from './ui'

const defaults: MonitorInput = {
  name: '',
  url: '',
  interval_seconds: 60,
  timeout_ms: 5000,
  expected_status_min: 200,
  expected_status_max: 299,
  consecutive_failures_to_open: 2,
  consecutive_successes_to_close: 2,
}

export function MonitorForm({ monitor, onClose }: { monitor?: Monitor; onClose: () => void }) {
  const client = useQueryClient()
  const save = useMutation({
    mutationFn: (input: object) =>
      monitor ? api('PATCH', `/monitors/${monitor.id}`, input) : api('POST', '/monitors', input),
    onSuccess: () => {
      onClose()
      return client.invalidateQueries({ queryKey: ['monitors'] })
    },
  })
  const values = monitor ?? defaults
  const number = (name: keyof MonitorInput, label: string, min: number, max: number) => (
    <Field
      label={label}
      name={name}
      type="number"
      min={min}
      max={max}
      defaultValue={values[name]}
    />
  )

  return (
    <form
      aria-label={monitor ? `Edit ${monitor.name}` : 'Add monitor'}
      className="my-6 rounded border border-slate-300 p-4"
      onSubmit={(event) => {
        event.preventDefault()
        const { name, url, ...numbers } = Object.fromEntries(new FormData(event.currentTarget))
        save.mutate({
          name,
          url,
          ...Object.fromEntries(Object.entries(numbers).map(([key, value]) => [key, Number(value)])),
        })
      }}
    >
      <h2 className="mb-4 text-lg font-semibold">
        {monitor ? `Edit ${monitor.name}` : 'Add monitor'}
      </h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" name="name" maxLength={100} defaultValue={values.name} autoFocus />
        <Field
          label="URL"
          name="url"
          type="url"
          placeholder="https://example.com/health"
          defaultValue={values.url}
        />
        {number('interval_seconds', 'Check every (seconds)', 30, 86400)}
        {number('timeout_ms', 'Timeout (milliseconds)', 500, 20000)}
        {number('expected_status_min', 'Lowest healthy HTTP status', 100, 599)}
        {number('expected_status_max', 'Highest healthy HTTP status', 100, 599)}
        {number('consecutive_failures_to_open', 'Failures in a row to open an incident', 1, 10)}
        {number('consecutive_successes_to_close', 'Successes in a row to resolve it', 1, 10)}
      </div>
      <ErrorMessage error={save.error} />
      <div className="mt-4 flex gap-2">
        <Button type="submit" primary disabled={save.isPending}>
          Save
        </Button>
        <Button onClick={onClose}>Cancel</Button>
      </div>
    </form>
  )
}
