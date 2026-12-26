import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { App } from './App'

function renderWith(fetchMock: () => Promise<Response>) {
  vi.stubGlobal('fetch', vi.fn(fetchMock))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )
}

test('shows a loading state before the API answers', () => {
  renderWith(() => new Promise(() => {}))
  expect(screen.getByRole('status')).toHaveTextContent('Checking system status')
})

test('shows ready when the API and database answer', async () => {
  renderWith(async () => Response.json({ status: 'ok' }))
  expect(await screen.findByText(/API and database are reachable/)).toBeVisible()
})

test('distinguishes a database outage from an API outage', async () => {
  renderWith(async () =>
    Response.json({ error: { code: 'database_unavailable', message: '' } }, { status: 503 }),
  )
  expect(await screen.findByText(/database is unreachable/)).toBeVisible()
})

test('reports the API as unreachable when the proxy returns a non-JSON error', async () => {
  renderWith(async () => new Response('', { status: 500 }))
  expect(await screen.findByText('API is unreachable')).toBeVisible()
})
