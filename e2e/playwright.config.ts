import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'tests',
  // The outage test waits for real checks, which are at least 30 seconds apart.
  timeout: 150_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: 4,
  forbidOnly: true,
  reporter: 'list',
  use: { baseURL: 'http://localhost:8080', screenshot: 'only-on-failure' },
})
