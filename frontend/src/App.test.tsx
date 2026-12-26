import { QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { createQueryClient } from './api'
import { App } from './App'
import { duration } from './format'

const input = {
  name: 'Demo',
  url: 'https://example.com/',
  interval_seconds: 60,
  timeout_ms: 5000,
  expected_status_min: 200,
  expected_status_max: 299,
  consecutive_failures_to_open: 2,
  consecutive_successes_to_close: 2,
}
const monitor = { ...input, id: 7, enabled: true, last_check: null }
const noContent = () => new Response(null, { status: 204 })
const failure = (status: number, code: string, message: string) => () =>
  Response.json({ error: { code, message } }, { status })
const list = (...items: object[]) => () => Response.json({ items, total: items.length })

const worker = (worker_healthy: boolean) => () =>
  Response.json({ worker_healthy, worker_last_seen_at: '2026-12-25T10:00:00Z' })
const checked = (outcome: string, http_status: number | null, error_code: string | null) => ({
  ...monitor,
  last_check: {
    checked_at: '2026-12-25T10:00:00Z',
    outcome,
    http_status,
    duration_ms: 42,
    error_code,
  },
})

const incident = {
  id: 3,
  monitor_name: 'Demo',
  opened_at: '2026-12-25T10:00:00Z',
  resolved_at: null as string | null,
  http_status: 503 as number | null,
  error_code: 'unexpected_status',
}

type Routes = Record<string, () => Response | Promise<Response>>

function renderApp(routes: Routes) {
  const all: Routes = { 'GET /session': noContent, 'GET /monitors?limit=100': list(), 'GET /overview': worker(true), 'GET /incidents?limit=20': list(), 'GET /alerts?limit=100': list(), ...routes }
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const route = `${init.method} ${url.replace('/api/v1', '')}`
    if (!all[route]) throw new Error(`Unexpected request: ${route}`)
    return all[route]()
  })
  vi.stubGlobal('fetch', fetchMock)
  render(
    <QueryClientProvider client={createQueryClient()}>
      <App />
    </QueryClientProvider>,
  )
  return {
    routes: all,
    sent: (method: string) =>
      fetchMock.mock.calls
        .filter(([, init]) => init.method === method)
        .map(([url, init]) => [url, init.body && JSON.parse(String(init.body))]),
  }
}

test('logging in leads to the monitor list', async () => {
  const { sent } = renderApp({
    'GET /session': failure(401, 'not_authenticated', 'Please log in.'),
    'POST /session': noContent,
  })
  fireEvent.change(await screen.findByLabelText('Administrator password'), {
    target: { value: 'pw' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Log in' }))
  expect(await screen.findByText(/No monitors yet/)).toBeVisible()
  expect(sent('POST')).toEqual([['/api/v1/session', { password: 'pw' }]])
})

test('a wrong password shows the reason', async () => {
  renderApp({
    'GET /session': failure(401, 'not_authenticated', 'Please log in.'),
    'POST /session': failure(401, 'wrong_password', 'Wrong password.'),
  })
  await screen.findByLabelText('Administrator password')
  fireEvent.submit(screen.getByRole('button', { name: 'Log in' }).closest('form')!)
  expect(await screen.findByRole('alert')).toHaveTextContent('Wrong password.')
})

test('an unreachable API shows an error and recovers on retry', async () => {
  const { routes } = renderApp({ 'GET /session': () => new Response('', { status: 502 }) })
  expect(await screen.findByRole('alert')).toHaveTextContent('The API is unreachable.')
  routes['GET /session'] = noContent
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText(/No monitors yet/)).toBeVisible()
})

test('a login that expires mid-use returns to the login page', async () => {
  renderApp({
    'GET /monitors?limit=100': failure(401, 'not_authenticated', 'Please log in.'),
  })
  expect(await screen.findByLabelText('Administrator password')).toBeVisible()
})

test('creating a monitor sends numbers and shows it in the list', async () => {
  const { routes, sent } = renderApp({ 'POST /monitors': () => Response.json(monitor) })
  fireEvent.click(await screen.findByRole('button', { name: 'Add monitor' }))
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Demo' } })
  fireEvent.change(screen.getByLabelText('URL'), { target: { value: 'https://example.com' } })
  routes['GET /monitors?limit=100'] = list(monitor)
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('row', { name: /Demo.*Waiting for first check/ })).toBeVisible()
  expect(screen.queryByRole('form')).not.toBeInTheDocument()
  expect(sent('POST')).toEqual([['/api/v1/monitors', { ...input, url: 'https://example.com' }]])
})

test('a rejected edit keeps the form open with the reason', async () => {
  renderApp({
    'GET /monitors?limit=100': list(monitor),
    'PATCH /monitors/7': () =>
      Response.json(
        {
          error: {
            code: 'validation_error',
            message: 'Some values are not valid.',
            fields: [{ field: 'url', message: 'Bad URL.' }],
          },
        },
        { status: 422 },
      ),
  })
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Demo' }))
  expect(screen.getByLabelText('Name')).toHaveValue('Demo')
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('url: Bad URL.')
  expect(screen.getByRole('form', { name: 'Edit Demo' })).toBeVisible()
})

test.each([
  [checked('UP', 200, null), /● Up HTTP 200 in 42 ms/],
  [checked('DOWN', 500, 'unexpected_status'), /✕ Down HTTP 500 in 42 ms/],
  [checked('DOWN', null, 'timeout'), /✕ Down No response in time/],
  [checked('ERROR', null, 'blocked_target'), /! Not checked Private address, not allowed/],
  [{ ...checked('UP', 200, null), enabled: false }, /Paused HTTP 200/],
])('shows the result of the last check (%#)', async (item, expected) => {
  renderApp({ 'GET /monitors?limit=100': list(item) })
  expect(await screen.findByRole('row', { name: expected })).toBeVisible()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a stopped worker is announced and states are marked as last known', async () => {
  renderApp({
    'GET /monitors?limit=100': list(checked('UP', 200, null)),
    'GET /overview': worker(false),
  })
  expect(await screen.findByRole('alert')).toHaveTextContent(/Checks are not running.*last seen/)
  expect(await screen.findByRole('row', { name: /Up \(last known\)/ })).toBeVisible()
})

test('incidents show their cause and how long they lasted', async () => {
  renderApp({
    'GET /incidents?limit=20': list(
      { ...incident, id: 4, http_status: null, error_code: 'timeout' },
      { ...incident, resolved_at: '2026-12-25T11:02:05Z' },
    ),
  })
  expect(await screen.findByRole('row', { name: /Open.*No response in time.*Ongoing/ })).toBeVisible()
  expect(screen.getByRole('row', { name: /Resolved.*HTTP 503.*1 h 2 min/ })).toBeVisible()
})

test('alerts can be marked as read up to the newest one shown', async () => {
  const { routes, sent } = renderApp({
    'GET /alerts?limit=100': list(
      { id: 9, kind: 'RESOLVED', incident },
      { id: 8, kind: 'OPENED', incident },
    ),
    'POST /alerts/read': noContent,
  })
  expect(await screen.findByText('Demo is down: HTTP 503')).toBeVisible()
  expect(screen.getByText('Demo has recovered')).toBeVisible()
  routes['GET /alerts?limit=100'] = list()
  fireEvent.click(screen.getByRole('button', { name: 'Mark as read' }))
  await waitFor(() => expect(screen.queryByText('Demo has recovered')).not.toBeInTheDocument())
  expect(sent('POST')).toEqual([['/api/v1/alerts/read', { up_to_id: 9 }]])
})

test.each([
  ['2026-12-25T10:00:45Z', '45 s'],
  ['2026-12-25T10:01:00Z', '1 min 0 s'],
  ['2026-12-25T11:59:59Z', '1 h 59 min'],
  ['2026-12-27T13:00:00Z', '2 d 3 h'],
])('duration until %s is %s', (end, expected) => {
  expect(duration('2026-12-25T10:00:00Z', end)).toBe(expected)
})

test('pausing sends only the enabled flag and updates the row', async () => {
  const { routes, sent } = renderApp({
    'GET /monitors?limit=100': list(monitor),
    'PATCH /monitors/7': () => Response.json(monitor),
  })
  const pause = await screen.findByRole('button', { name: 'Pause Demo' })
  routes['GET /monitors?limit=100'] = list({ ...monitor, enabled: false })
  fireEvent.click(pause)
  expect(await screen.findByRole('button', { name: 'Resume Demo' })).toBeVisible()
  expect(sent('PATCH')).toEqual([['/api/v1/monitors/7', { enabled: false }]])
})

test('deleting happens only after confirmation', async () => {
  const { routes, sent } = renderApp({
    'GET /monitors?limit=100': list(monitor),
    'DELETE /monitors/7': noContent,
  })
  const button = await screen.findByRole('button', { name: 'Delete Demo' })
  vi.stubGlobal('confirm', () => false)
  fireEvent.click(button)
  expect(sent('DELETE')).toEqual([])
  vi.stubGlobal('confirm', () => true)
  routes['GET /monitors?limit=100'] = list()
  fireEvent.click(button)
  await waitFor(() => expect(sent('DELETE')).toHaveLength(1))
  expect(await screen.findByText(/No monitors yet/)).toBeVisible()
})
