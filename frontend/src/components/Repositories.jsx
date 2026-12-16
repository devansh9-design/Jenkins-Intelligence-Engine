import { useState, useEffect } from 'react'
import { Monitor } from './Workflows'

const base = '/api/v1/account'

async function account(path, method, signal) {
  const response = await fetch(base + path, {
    method,
    signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    cache: 'no-store',
  })
  if (response.status === 401) return null
  if (!response.ok) throw new Error('GitHub access unavailable. Check the installation and try again.')
  return response.status === 204 ? {} : response.json()
}

export default function Repositories() {
  const [data, setData] = useState({})
  const [version, reload] = useState(0)
  const [action, setAction] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        if (action) {
          await account(action.path, action.method, controller.signal)
          if (controller.signal.aborted) return
        }
        const user = await account('/me', 'GET', controller.signal)
        if (controller.signal.aborted) return
        if (!user) {
          setData({ signedOut: true })
          return
        }
        setData({ user })
        const repos = await account('/repositories', 'GET', controller.signal)
        if (!controller.signal.aborted) setData(repos ? { user, repos } : { signedOut: true })
      } catch {
        if (!controller.signal.aborted) setData((prev) => ({ user: prev.user, error: true }))
      }
    }
    // Delay mutations until after the effect's initial cleanup in development.
    const timer = setTimeout(load, 0)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [version, action])
  function update(path, method) {
    setData({})
    setAction(path ? { path, method } : null)
    reload((v) => v + 1)
  }
  const { user, repos, signedOut, error } = data
  const selected = repos?.find((repo) => repo.id === user.selected)
  if (signedOut)
    return (
      <section className="glass-panel">
        <h2>Connect your GitHub repositories</h2>
        <p>
          Choose which repositories the GitHub App can read. Inspect workflow runs and job steps without
          importing logs.
        </p>
        {new URLSearchParams(location.search).get('signin') === 'failed' && (
          <p role="alert">Sign-in was cancelled or expired. Please try again.</p>
        )}
        <a href={base + '/login'}>Sign in with GitHub</a>
      </section>
    )
  return (
    <>
      {user && (
        <div className="line">
          <strong>@{user.login}</strong>
          <a href={user.install_url} target="_blank" rel="noreferrer">
            Install GitHub App
          </a>
          <button onClick={() => update('/logout', 'POST')}>Sign out</button>
        </div>
      )}
      {error ? (
        <p role="alert">Unable to complete the request. Check access and retry.</p>
      ) : !repos ? (
        <p role="status">Checking GitHub access…</p>
      ) : !repos.length ? (
        <p>Install the app on GitHub, grant access to selected repositories, then refresh this list.</p>
      ) : (
        <div className="repo-form">
          <label>
            Connected repository
            <select
              value={selected?.id || ''}
              onChange={(e) => update('/selection/' + e.target.value, 'PUT')}
            >
              <option value="" disabled>
                Choose a repository
              </option>
              {repos.map((repo) => (
                <option key={repo.id} value={repo.id}>
                  {repo.full_name} · {repo.private ? 'Private' : 'Public'}
                </option>
              ))}
            </select>
          </label>
          {user.selected && <button onClick={() => update('/selection', 'DELETE')}>Forget selection</button>}
        </div>
      )}
      {(error || repos) && (
        <div className="line">
          <button onClick={() => update()}>Refresh repositories</button>
          <a href="https://github.com/settings/installations" target="_blank" rel="noreferrer">
            Manage GitHub access
          </a>
        </div>
      )}
      {selected && <Monitor key={selected.id} repo={selected.full_name} repoId={selected.id} />}
    </>
  )
}
