import { test, expect } from '@playwright/test'
import { exampleRuns } from '../src/services/examples'

async function setup(page) {
  const state = { offline: false, workers: false, runs: exampleRuns }
  await page.route('**/api/v1/**', (route) => {
    const path = new URL(route.request().url()).pathname.split('/').pop()
    if (state.offline || (state.workers && path === 'workers')) return route.fulfill({ status: 503 })
    const data = {
      status: { simulation_mode: true },
      'ci-runs': state.runs,
      jobs: [{ id: 1, job_name: 'test', status: 'success', stage: 'test', priority: 25, language: 'python' }],
      workers: [{ id: 'node-alpha', name: 'Node-Alpha', status: 'idle', cpu_load: 10, memory_load: 12 }],
      ...Object.fromEntries(exampleRuns.map((r) => [r.id, r])),
    }
    return route.fulfill({ json: data[path] || [] })
  })
  return state
}

test('a failed workers request leaves failure details readable', async ({ page }) => {
  const state = await setup(page)
  state.workers = true
  await page.goto('/#ci-failures')
  await expect(page.getByRole('status')).toContainText('Degraded')
  await page.getByRole('button', { name: /pagination test/ }).click()
  await expect(page.locator('pre')).toContainText('assert 7')
  state.workers = false
  await page.getByText('Retry', { exact: true }).click()
  await expect(page.getByRole('status')).toContainText('Live')
  await expect(page.locator('pre')).toBeVisible()
})

test('lost connection preserves the last data and recovers on the next poll', async ({ page }) => {
  const state = await setup(page)
  await page.goto('/#ci-failures')
  const health = page.getByRole('status')
  await expect(health).toContainText('Live')
  state.offline = true
  await expect(health).toContainText('Disconnected', { timeout: 8000 })
  await expect(page.locator('.run')).toHaveCount(3)
  state.offline = false
  state.runs = []
  await expect(health).toContainText('Live', { timeout: 8000 })
  await expect(page.getByText(/No failed runs received/)).toBeVisible()
})

test('mobile keeps CI and simulator counts separate and panels visible', async ({ page }) => {
  await setup(page)
  await page.setViewportSize({ width: 360, height: 810 })
  await page.goto('/#ci-failures')
  await expect(page.locator('.metrics b').first()).toHaveText('3')
  expect((await page.locator('article').boundingBox()).width).toBeGreaterThan(280)
  await page.getByText('Simulator', { exact: true }).click()
  await expect(page.locator('.metrics b').last()).toHaveText('0')
  await expect(page.getByText('Node-Alpha')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
})

test('demo works offline and allows selecting a different log', async ({ page }) => {
  let requests = 0
  await page.route('**/api/v1/**', (route) => {
    requests++
    return route.abort()
  })
  await page.goto('/#demo')
  await page.getByRole('button', { name: /example\/web/ }).click()
  await expect(page.locator('pre')).toContainText('ERESOLVE')
  await page.getByText('Benchmarks', { exact: true }).click()
  await expect(page.locator('progress')).toHaveCount(5)
  expect(requests).toBe(0)
})
