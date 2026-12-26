import { expect, test } from '@playwright/test'
import { expectAccessible, logIn } from './helpers'

const setMode = async (mode: string) => {
  const response = await fetch(`http://demo:9000/mode/${mode}`, { method: 'POST' })
  expect(response.ok).toBe(true)
}

test('an outage is detected, shown and resolved', async ({ page }) => {
  await setMode('healthy')
  await logIn(page)
  await page.goto('/monitors')
  await page.getByRole('button', { name: 'Add monitor' }).click()
  await page.getByLabel('Name', { exact: true }).fill('Outage demo')
  await page.getByLabel('URL', { exact: true }).fill('http://demo:9000/outage')
  await page.getByLabel('Check every (seconds)').fill('30')
  await page.getByLabel('Failures in a row to open an incident').fill('1')
  await page.getByLabel('Successes in a row to resolve it').fill('1')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('row', { name: /Outage demo.*Up HTTP 200/ })).toBeVisible()

  await setMode('error')
  await page.getByRole('link', { name: 'Outage demo' }).click()
  const incidents = page.getByRole('region', { name: 'Incidents' })
  await expect(incidents.getByRole('row', { name: /Open HTTP 500.*Ongoing/ })).toBeVisible({
    timeout: 45_000,
  })
  await expect(page.getByText('Outage demo is down: HTTP 500')).toBeVisible()
  await expect(page.getByText('1 of 2 checks succeeded. Too few for a percentage.')).toBeVisible()

  await setMode('healthy')
  await expect(incidents.getByRole('row', { name: /Resolved HTTP 500/ })).toBeVisible({
    timeout: 45_000,
  })
  await expect(page.getByText('Outage demo has recovered')).toBeVisible()

  // The page must agree with what the API stored.
  const id = page.url().split('/').pop()
  const { items } = await (await page.request.get(`/api/v1/monitors/${id}/checks`)).json()
  expect(items.map((check: { outcome: string }) => check.outcome)).toEqual(['UP', 'DOWN', 'UP'])
  await expect(page.getByRole('region', { name: 'Checks' }).locator('tbody tr')).toHaveCount(3)
  await expect(page.locator('.recharts-surface').first()).toBeVisible()
  await page.getByText('Show as table').click()
  await expectAccessible(page)
})
