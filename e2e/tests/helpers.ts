import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

export async function logIn(page: Page) {
  const response = await page.request.post('/api/v1/session', {
    data: { password: process.env.ADMIN_PASSWORD },
  })
  expect(response.status()).toBe(204)
}

export async function createMonitor(page: Page, fields: { name: string; url: string }) {
  const response = await page.request.post('/api/v1/monitors', { data: fields })
  expect(response.status()).toBe(201)
  return (await response.json()).id as number
}

/** Checks the page as it is now against WCAG 2 A and AA. */
export async function expectAccessible(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  expect(violations.map(({ id, nodes }) => `${id}: ${nodes.map((n) => n.html).join('\n')}`)).toEqual(
    [],
  )
}

export async function expectNoSidewaysScroll(page: Page) {
  const [content, viewport] = await page.evaluate(() => [
    document.documentElement.scrollWidth,
    document.documentElement.clientWidth,
  ])
  expect(content).toBeLessThanOrEqual(viewport)
}
