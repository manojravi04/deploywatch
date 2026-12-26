import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { createQueryClient } from './api'
import { App } from './App'
import { availability, duration } from './format'

const input = {
  name: 'Demo',
  url: 'https://example.com/',
  interval_seconds: 60,
  timeout_ms: 5000,
  expected_status_min: 200,
  expected_status_max: 299,
  consecutive_failures_to_open: 2,
  consecutive_successes_to_close: 2,
  public: false,
}
const monitor = { ...input, id: 7, enabled: true, last_check: null }
const noContent = () => new Response(null, { status: 204 })
const failure = (status: number, code: string, message: string) => () =>
  Response.json({ error: { code, message } }, { status })
const list = (...items: object[]) => () => Response.json({ items, total: items.length })

const worker = (worker_healthy: boolean) => () =>
  Response.json({
    worker_healthy,
    worker_last_seen_at: '2026-12-25T10:00:00Z',
    monitors: { up: 3, down: 1, not_checked: 0, waiting: 0, paused: 2 },
    open_incidents: 1,
  })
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
  monitor_id: 7,
  monitor_name: 'Demo',
  opened_at: '2026-12-25T10:00:00Z',
  resolved_at: null as string | null,
  http_status: 503 as number | null,
  error_code: 'unexpected_status',
}

type Routes = Record<string, () => Response | Promise<Response>>

function renderApp(routes: Routes, page = '/monitors') {
  const all: Routes = { 'GET /session': noContent, 'GET /monitors?limit=100': list(), 'GET /overview': worker(true), 'GET /incidents?limit=5&offset=0': list(), 'GET /alerts?limit=100': list(), ...routes }
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const route = `${init.method} ${url.replace('/api/v1', '')}`
    if (!all[route]) throw new Error(`Unexpected request: ${route}`)
    return all[route]()
  })
  vi.stubGlobal('fetch', fetchMock)
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[page]}>
        <App />
      </MemoryRouter>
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
  [checked('UP', 200, null), /Up HTTP 200 in 42 ms/],
  [checked('DOWN', 500, 'unexpected_status'), /Down HTTP 500 in 42 ms/],
  [checked('DOWN', null, 'timeout'), /Down No response in time/],
  [checked('ERROR', null, 'blocked_target'), /Not checked Private address, not allowed/],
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
    'GET /incidents?limit=20&offset=0': list(
      { ...incident, id: 4, http_status: null, error_code: 'timeout' },
      { ...incident, resolved_at: '2026-12-25T11:02:05Z' },
    ),
    'GET /incidents?limit=20&offset=0&status=open': list(),
  }, '/incidents')
  expect(await screen.findByRole('row', { name: /Open.*No response in time.*Ongoing/ })).toBeVisible()
  expect(screen.getByRole('row', { name: /Resolved.*HTTP 503.*1 h 2 min/ })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Open' }))
  expect(await screen.findByText('No open incidents.')).toBeVisible()
})

test('alerts can be marked as read up to the newest one shown', async () => {
  const { routes, sent } = renderApp({
    'GET /alerts?limit=100': list(
      { id: 9, kind: 'RESOLVED', webhook_status: 'FAILED', incident },
      { id: 8, kind: 'OPENED', incident },
    ),
    'POST /alerts/read': noContent,
  })
  expect(await screen.findByText('Demo is down: HTTP 503')).toBeVisible()
  expect(screen.getByText('Demo has recovered (webhook not delivered)')).toBeVisible()
  routes['GET /alerts?limit=100'] = list()
  fireEvent.click(screen.getByRole('button', { name: 'Mark as read' }))
  await waitFor(() => expect(screen.queryByText(/Demo has recovered/)).not.toBeInTheDocument())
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

test('the overview counts states and links to the filtered list', async () => {
  renderApp({ 'GET /monitors?limit=100': list(checked('UP', 200, null)) }, '/')
  expect(await screen.findByText('1 service is down')).toBeVisible()
  expect(screen.getByRole('link', { name: /Up 3/ })).toBeVisible()
  fireEvent.click(screen.getByRole('link', { name: /Paused 2/ }))
  expect(await screen.findByText('No monitors match these filters.')).toBeVisible()
  fireEvent.change(screen.getByLabelText('State'), { target: { value: '' } })
  expect(await screen.findByRole('row', { name: /Demo/ })).toBeVisible()
  fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'EXAMPLE.org' } })
  expect(await screen.findByText('No monitors match these filters.')).toBeVisible()
})

test('the overview never claims services are up while checks are not running', async () => {
  renderApp({ 'GET /overview': worker(false) }, '/')
  expect(await screen.findByText(/Current state unknown/)).toBeVisible()
})

const bucket = (minute: number, up: number, down: number, median_ms: number | null) => ({
  start: `2026-12-25T10:0${minute}:00Z`,
  up,
  down,
  not_checked: 0,
  median_ms,
})

test('monitor details show measured values and leave out empty periods', async () => {
  const history = {
    start: '2026-12-25T10:00:00Z',
    end: '2026-12-25T10:04:00Z',
    bucket_seconds: 60,
    up: 11,
    down: 2,
    not_checked: 0,
    availability: 11 / 13,
    buckets: [bucket(0, 10, 0, 21), bucket(1, 0, 0, null), bucket(2, 0, 2, null), bucket(3, 1, 0, 1234)],
  }
  renderApp(
    {
      'GET /monitors/7': () => Response.json(checked('UP', 200, null)),
      'GET /monitors/7/history?window=1h': () => Response.json(history),
      'GET /monitors/7/incidents?limit=5&offset=0': list({ ...incident }),
      'GET /monitors/7/checks?limit=10&offset=0': () =>
        Response.json({ items: [checked('UP', 200, null).last_check], total: 11 }),
      'GET /monitors/7/checks?limit=10&offset=10': () =>
        Response.json({ items: [checked('DOWN', null, 'timeout').last_check], total: 11 }),
    },
    '/monitors/7',
  )
  expect(await screen.findByRole('heading', { name: 'Demo' })).toBeVisible()
  expect(
    await screen.findByText('84.61% availability: 11 of 13 checks succeeded.'),
  ).toBeVisible()
  const table = (await screen.findByText('Show as table')).closest('details')!
  const rows = [...table.querySelectorAll('tbody tr')].map((row) =>
    [...row.querySelectorAll('td')].map((cell) => cell.textContent),
  )
  expect(rows).toEqual([
    ['1,234 ms', '1 of 1 succeeded'],
    ['No response', '0 of 2 succeeded'],
    ['21 ms', '10 of 10 succeeded'],
  ])
  fireEvent.click(screen.getByRole('button', { name: 'Older' }))
  expect(await screen.findByText('No response in time')).toBeVisible()
  expect(screen.getByText('11–11 of 11')).toBeVisible()
})

test('a deleted monitor and an unknown page are explained', async () => {
  const missing = failure(404, 'monitor_not_found', 'No such monitor.')
  renderApp(
    {
      'GET /monitors/8': missing,
    },
    '/monitors/8',
  )
  expect(await screen.findByRole('alert')).toHaveTextContent('No such monitor.')
  cleanup()
  renderApp({}, '/nowhere')
  expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeVisible()
})

test.each([
  [0, 0, 'No checks in this period.'],
  [9, 0, '9 of 9 checks succeeded. Too few for a percentage.'],
  [10, 0, '100% availability: 10 of 10 checks succeeded.'],
  [99_999, 1, '99.99% availability: 99,999 of 100,000 checks succeeded.'],
])('availability of %i up and %i down', (up, down, expected) => {
  expect(availability({ up, down })).toBe(expected)
})

test('making a monitor public is sent with the form', async () => {
  const { sent } = renderApp({
    'GET /monitors?limit=100': list(monitor),
    'PATCH /monitors/7': () => Response.json(monitor),
  })
  fireEvent.click(await screen.findByRole('button', { name: 'Edit Demo' }))
  fireEvent.click(screen.getByRole('checkbox', { name: /public status page/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() =>
    expect(sent('PATCH')).toEqual([['/api/v1/monitors/7', { ...input, public: true }]]),
  )
})

const service = { name: 'Shop', state: 'up', up: 20, down: 0 }

test.each([
  [true, [service], 'All services are up'],
  [true, [service, { ...service, state: 'down' }], 'Some services are down'],
  [true, [service, { ...service, state: 'paused' }], 'Some services are not being checked'],
  [false, [service], /Current state unknown/],
  [true, [], 'No services are published here.'],
])('the status page needs no login (%#)', async (worker_healthy, monitors, expected) => {
  renderApp(
    {
      // Any other request, such as a session check, would fail the test.
      'GET /session': () => {
        throw new Error('The status page must not ask for a session')
      },
      'GET /status': () => Response.json({ worker_healthy, monitors, incidents: [] }),
    },
    '/status',
  )
  expect(await screen.findByText(expected)).toBeVisible()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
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
