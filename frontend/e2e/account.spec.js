import { test, expect } from '@playwright/test'
test.use({ baseURL: 'http://127.0.0.1:5197', viewport: { width: 360, height: 810 } })

test('account onboarding, saved selection, workflow details and sign out', async ({ page }) => {
  let selected = null,
    signedIn = true,
    installed = false
  await page.route('**/api/v1/account/**', (route) => {
    const req = route.request()
    const key = req.method() + ' ' + new URL(req.url()).pathname.split('/account/')[1]
    const json = (value) => route.fulfill({ json: value })
    switch (key) {
      case 'GET me':
        return signedIn
          ? json({
              login: 'example',
              account_id: 33,
              selected,
              install_url: 'https://github.com/apps/example/installations/new',
            })
          : route.fulfill({ status: 401 })
      case 'GET repositories':
        return json(installed ? [{ id: 42, full_name: 'example/project', private: false }] : [])
      case 'PUT selection/42':
        selected = 42
        return json({ selected })
      case 'DELETE selection':
        selected = null
        return route.fulfill({ status: 204 })
      case 'POST logout':
        signedIn = false
        return route.fulfill({ status: 204 })
      case 'POST repositories/42/jobs/2/diagnosis':
        return json({
          ai_available: true,
          ai:
            new URL(req.url()).searchParams.get('ai') === 'true'
              ? {
                  root_cause: 'Pagination returned nine items.',
                  suggested_fix: 'Correct the slice endpoint.',
                }
              : null,
          category: 'test_failure',
          method: 'Local rules',
          evidence: ['AssertionError: expected 10'],
          fix: 'Run pytest in isolation.',
        })
      case 'GET repositories/42/runs':
        return json({
          workflow_runs: [
            {
              id: 11,
              name: 'Tests',
              run_number: 7,
              status: 'completed',
              conclusion: 'failure',
              run_attempt: 2,
              created_at: '2026-01-01T00:00:00Z',
            },
          ],
        })
      case 'GET repositories/42/runs/11/attempts/2/jobs':
        return json({
          jobs: [
            {
              id: 2,
              conclusion: 'failure',
              name: 'Unit tests',
              steps: [{ number: 1, name: 'Run pytest', conclusion: 'failure' }],
            },
          ],
        })
      default:
        return route.fulfill({ status: 404 })
    }
  })
  await page.goto('/')
  await expect(page.getByText(/Install the app on GitHub/)).toBeVisible()
  installed = true
  await page.getByText('Refresh repositories').click()
  await page.getByRole('combobox').selectOption('42')
  const run = page.getByRole('button', { name: /Tests #7/ })
  await expect(run).toBeVisible()
  selected = null // Simulate the server losing its temporary database.
  await page.reload()
  await expect(page.getByText('AssertionError: expected 10')).toBeVisible()
  await run.click()
  await expect(page.getByText('Run pytest', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  await expect(page.getByText('AI suggestion · Groq')).toHaveCount(0)
  await page.getByRole('button', { name: /Send displayed evidence/ }).click()
  await expect(page.getByText('Correct the slice endpoint.')).toBeVisible()
  await page.getByText('Forget selection').click()
  await expect(page.getByRole('combobox')).toHaveValue('')
  await expect(run).toHaveCount(0)
  await page.getByText('Sign out').click()
  await expect(page.getByText('Sign in with GitHub')).toHaveAttribute('href', '/api/v1/account/login')
})
