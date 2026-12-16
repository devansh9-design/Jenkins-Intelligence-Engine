const repoPattern = /^(?:https:\/\/github\.com\/)?([a-z0-9-]+)\/([a-z0-9_.-]+)\/?$/i

export function repositoryName(input) {
  const match = input.trim().match(repoPattern)
  if (!match || ['.', '..'].includes(match[2])) return null
  return match[1] + '/' + match[2]
}

export async function github(repo, path, key, signal, repoId) {
  const url = repoId
    ? '/api/v1/account/repositories/' + repoId + '/' + path.split('?')[0]
    : 'https://api.github.com/repos/' + repo + '/actions/' + path
  const response = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    credentials: repoId ? 'same-origin' : 'omit',
    headers: { Accept: 'application/vnd.github+json' },
  })
  const failure = (message) => Object.assign(new Error(message), { status: response.status })
  if (response.status === 401) throw failure('Sign in to GitHub again to continue.')
  if (repoId && [403, 404].includes(response.status))
    throw failure('Access unavailable. Refresh your repository list or check the app installation.')
  if (response.status === 404) throw failure('Repository or workflow unavailable. Check that it is public.')
  if ([403, 429].includes(response.status))
    throw failure('GitHub restricted this request. Check access or try again later.')
  if (!response.ok) throw new Error('GitHub returned HTTP ' + response.status)
  const body = await response.json()
  if (!Array.isArray(body[key])) throw new Error('Unexpected response from GitHub.')
  return body[key]
}

export function duration(run) {
  if (run.status !== 'completed' || !run.run_started_at) return null
  const seconds = Math.round((Date.parse(run.updated_at) - Date.parse(run.run_started_at)) / 1000)
  return seconds >= 0 ? seconds : null
}

export function summarize(runs) {
  const finished = runs.filter((r) => ['success', 'failure', 'timed_out'].includes(r.conclusion))
  const passed = finished.filter((r) => r.conclusion === 'success').length
  const times = finished.map(duration).filter((n) => n !== null)
  return {
    'In progress or queued': runs.filter((r) => r.status !== 'completed').length,
    'Failed or timed out': finished.length - passed,
    'Success rate': finished.length ? Math.round((100 * passed) / finished.length) + '%' : '—',
    'Mean duration': times.length ? Math.round(times.reduce((a, b) => a + b, 0) / times.length) + 's' : '—',
  }
}
