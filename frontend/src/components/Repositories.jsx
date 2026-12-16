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

// Keep only a public repository ID. GitHub and the server recheck access on restore.
function remember(key, id) {
  try {
    if (id) localStorage.setItem(key, String(id))
    else localStorage.removeItem(key)
  } catch {
    /* Storage is optional. */
  }
}
async function restore(user, repos, action, signal) {
  const key = 'ci.publicRepo.' + user.account_id
  if (action?.method === 'DELETE') remember(key, null)
  if (user.selected) {
    const repo = repos.find((r) => r.id === user.selected)
    remember(key, repo && !repo.private ? repo.id : null)
    return
  }
  let id
  try {
    id = localStorage.getItem(key)
  } catch {
    return
  }
  if (!id) return
  const repo = repos.find((r) => String(r.id) === id && !r.private)
  if (!repo) {
    remember(key, null)
    return
  }
  const result = await account('/selection/' + repo.id, 'PUT', signal)
  if (result) user.selected = repo.id
}

export default function Repositories({ openWorkflows }) {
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
        if (repos && !controller.signal.aborted) await restore(user, repos, action, controller.signal)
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
      <section className="glass-panel intro">
        <small>GITHUB ACTIONS</small>
        <h2>Find the step that broke the build</h2>
        <p>
          Explore a public repository without signing in. Connect an installed repository to see failed steps,
          relevant log lines and suggested fixes.
        </p>
        {new URLSearchParams(location.search).get('signin') === 'failed' && (
          <p role="alert">Sign-in was cancelled or expired. Please try again.</p>
        )}
        <div className="entry">
          <button onClick={openWorkflows}>Explore public workflows →</button>
          <a href={base + '/login'}>Sign in with GitHub</a>
        </div>
      </section>
    )
  return (
    <>
      {user && (
        <div className="line">
          <strong>@{user.login}</strong>
          <a href={user.install_url} target="_blank" rel="noreferrer">
            {repos?.length ? 'Add repositories' : 'Install GitHub App'}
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
      {selected && (
        <Monitor
          diagnostics={!selected.private}
          key={selected.id}
          repo={selected.full_name}
          repoId={selected.id}
        />
      )}
    </>
  )
}
