const configured = import.meta.env.VITE_API_BASE_URL?.trim()
export const apiBase = (
  configured || (import.meta.env.DEV ? 'http://localhost:8000/api/v1' : '/api/v1')
).replace(/\/+$/, '')

export const endpoints = {
  runs: ['CI failures', '/ci-runs?limit=20'],
  jobs: ['Builds', '/jobs?limit=30'],
  queue: ['Queue', '/jobs/queue'],
  workers: ['Workers', '/workers'],
  status: ['Simulator status', '/status'],
}

export async function request(path, signal) {
  const response = await fetch(apiBase + path, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
  })
  if (!response.ok) throw new Error('HTTP ' + response.status)
  return response.json()
}
