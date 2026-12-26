import { expect, test } from '@playwright/test'
import { createMonitor, expectAccessible, expectNoSidewaysScroll, logIn } from './helpers'

test('the login page is accessible', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByLabel('Administrator password')).toBeVisible()
  await expectAccessible(page)
})

for (const [device, viewport] of Object.entries({
  desktop: { width: 1280, height: 800 },
  phone: { width: 375, height: 700 },
})) {
  test(`every page is accessible and fits on a ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await logIn(page)
    // The worker refuses this private address, so nothing outside the test is contacted.
    const name = `Private ${device} ${'long-name-'.repeat(6)}`
    const id = await createMonitor(page, { name, url: `http://db:5432/${device}` })

    await page.goto('/')
    await expect(page.getByRole('link', { name: /Not checked [1-9]/ })).toBeVisible()
    await expectAccessible(page)
    await expectNoSidewaysScroll(page)

    await page.goto('/monitors')
    await expect(page.getByRole('row', { name: new RegExp(`${name}.*Not checked`) })).toBeVisible()
    await page.getByRole('button', { name: 'Add monitor' }).click()
    await expectAccessible(page)
    await expectNoSidewaysScroll(page)

    await page.goto(`/monitors/${id}`)
    await expect(page.getByText('No checks in this period.')).toBeVisible()
    await expect(page.getByRole('region', { name: 'Checks' })).toBeVisible()
    await expectAccessible(page)
    await expectNoSidewaysScroll(page)

    await page.goto('/incidents')
    await expect(page.getByRole('heading', { name: 'Incidents' })).toBeVisible()
    await expectAccessible(page)
    await expectNoSidewaysScroll(page)
  })
}

test('visitors can read the status page without logging in', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 700 })
  await page.goto('/status')
  await expect(page.getByRole('row', { name: /Demo service.*Up/ }).first()).toBeVisible()
  await expect(page.getByText('demo:9000')).toHaveCount(0)
  await expectAccessible(page)
  await expectNoSidewaysScroll(page)
  await page.goto('/monitors')
  await expect(page.getByLabel('Administrator password')).toBeVisible()
})

test('a monitor can be added using only the keyboard', async ({ page }) => {
  await page.goto('/monitors')
  await page.getByLabel('Administrator password').waitFor()
  await page.keyboard.press('Tab')
  await page.keyboard.type(process.env.ADMIN_PASSWORD!)
  await page.keyboard.press('Enter')

  const add = page.getByRole('button', { name: 'Add monitor' })
  await add.waitFor()
  for (let presses = 0; presses < 15; presses++) {
    await page.keyboard.press('Tab')
    if (await add.evaluate((element) => element === document.activeElement)) break
  }
  await expect(add).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('Name', { exact: true })).toBeFocused()
  await page.keyboard.type('Keyboard')
  await page.keyboard.press('Tab')
  await page.keyboard.type('http://db:5432/keyboard')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('link', { name: 'Keyboard' })).toBeVisible()
})
