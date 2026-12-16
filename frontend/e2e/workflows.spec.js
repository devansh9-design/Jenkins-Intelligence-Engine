import { test, expect } from '@playwright/test'

test('public runs, job steps, repository change and unavailable data', async ({ page }) => {
  const run = {
    id: 11,
    run_number: 7,
    name: 'Tests',
    head_branch: 'main',
    run_attempt: 2,
    status: 'completed',
    conclusion: 'failure',
    created_at: '2026-01-01T00:00:00Z',
    run_started_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:01:00Z',
  }
  await page.route('https://api.github.com/**', (route) => {
    const url = route.request().url()
    if (url.includes('/example/none/')) return route.fulfill({ status: 404 })
    if (url.includes('/runs/11/attempts/2/jobs'))
      return route.fulfill({
        json: {
          jobs: [
            { id: 2, name: 'Unit tests', steps: [{ number: 1, name: 'Run pytest', conclusion: 'failure' }] },
          ],
        },
      })
    return route.fulfill({
      json: {
        workflow_runs: [
          run,
          { ...run, id: 12, run_number: 6, conclusion: 'success' },
          { ...run, id: 13, run_number: 5, conclusion: 'cancelled' },
        ],
      },
    })
  })
  await page.setViewportSize({ width: 360, height: 810 })
  await page.goto('/')
  await expect(page.getByText('50%')).toBeVisible()
  await expect(page.getByText('60s', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Failures (1)' }).click()
  await expect(page.locator('.run')).toHaveCount(1)
  await page.getByRole('button', { name: /Tests #7/ }).click()
  await expect(page.locator(".job-details")).toBeFocused()
  await expect(page.getByText('Run pytest')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  await page.getByRole('textbox').fill('https://github.com/example/none')
  await page.getByText('Load workflows').click()
  await expect(page.getByRole('alert')).toContainText('unavailable')
  await expect(page.locator('.run')).toHaveCount(0)
})

test('refreshes a public run and preserves a previous result on rate limiting', async ({ page }) => {
  let count = 0
  await page.route('https://api.github.com/**', (route) => {
    count++
    if (count > 2) return route.fulfill({ status: 429 })
    return route.fulfill({
      json: {
        workflow_runs: [
          {
            id: 1,
            name: 'Build',
            run_number: 10,
            status: count === 1 ? 'queued' : 'completed',
            conclusion: count === 1 ? null : 'success',
            created_at: '2026-01-01T00:00:00Z',
          },
        ],
      },
    })
  })
  await page.goto('/')
  await expect(page.locator('.run')).toContainText('queued')
  await page.getByText('Refresh runs').click()
  await expect(page.locator('.run')).toContainText('success')
  await page.getByText('Refresh runs').click()
  await expect(page.getByRole('alert')).toContainText('Showing previous results')
  await expect(page.locator('.run')).toContainText('success')
})
