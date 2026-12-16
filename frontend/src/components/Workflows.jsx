import { useEffect, useState } from 'react'
import { github, repositoryName, duration, summarize } from '../services/workflows'

import Diagnosis from './Diagnosis'
const failed = (item) => ['failure', 'timed_out'].includes(item.conclusion)
const initial = 'devansh9-design/Jenkins-Intelligence-Engine'

function useGitHub(repo, path, key, refresh, repoId) {
  const [result, setResult] = useState({})
  const [version, setVersion] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    let timer
    async function load(first = false) {
      if (first || !document.hidden) {
        try {
          const data = await github(repo, path, key, controller.signal, repoId)
          if (controller.signal.aborted) return
          setResult({ data, updated: new Date(), error: null })
        } catch (error) {
          if (controller.signal.aborted) return
          setResult((old) => ({
            ...(repoId && [401, 403, 404].includes(error.status) ? {} : old),
            error: error.message || 'Could not reach GitHub.',
          }))
          if (!refresh || [401, 403, 404, 429].includes(error.status)) return
        }
      }
      if (refresh) timer = setTimeout(load, 180000)
    }
    timer = setTimeout(() => load(true), 0)
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [repo, path, key, refresh, version, repoId])
  return { ...result, reload: () => setVersion((n) => n + 1) }
}

function Jobs({ repo, run, repoId, diagnostics }) {
  const { data, error, reload } = useGitHub(
    repo,
    'runs/' + run.id + '/attempts/' + run.run_attempt + '/jobs?per_page=100',
    'jobs',
    run.status !== 'completed',
    repoId,
  )
  return (
    <article className="glass-panel job-details" tabIndex={-1}>
      <div className="line">
        <h2>
          {run.name} #{run.run_number}
        </h2>
        <a href={'https://github.com/' + repo + '/actions/runs/' + run.id} target="_blank" rel="noreferrer">
          Open run on GitHub
        </a>
      </div>
      <p>{run.display_title}</p>
      <p>
        {run.head_branch} · {run.head_sha?.slice(0, 7)} · Attempt {run.run_attempt}
      </p>
      {error && (
        <div role="alert" className="notice">
          {error} <button onClick={reload}>Retry jobs</button>
        </div>
      )}
      {!error && !data && <p>Loading jobs…</p>}
      {data?.length === 0 && <p>No jobs reported yet.</p>}
      {data?.map((job) => (
        <section key={job.id} className="job">
          <div className="line">
            <strong>{job.name}</strong>
            <span>{job.conclusion || job.status}</span>
          </div>
          <p>{job.runner_name || 'Runner pending'}</p>
          {job.steps?.map((step) => (
            <p key={step.number} className="line">
              <span>{step.name}</span>
              <span className={step.conclusion === 'failure' ? 'problem' : 'state'}>
                {step.conclusion || step.status}
              </span>
            </p>
          ))}
          {diagnostics && failed(job) && (
            <Diagnosis repoId={repoId} jobId={job.id} automatic={data.find(failed) === job} />
          )}
        </section>
      ))}
      {data?.length === 100 && <p>Showing the first 100 jobs. Open GitHub for the complete run.</p>}
    </article>
  )
}

export function Monitor({ repo, repoId, diagnostics = false }) {
  const { data, updated, error, reload } = useGitHub(repo, 'runs?per_page=20', 'workflow_runs', true, repoId)
  const [selected, select] = useState(null)
  const [failuresOnly, filterFailures] = useState(false)
  const failures = data?.filter(failed) ?? []
  function inspect(id) {
    select(id)
    if (window.matchMedia('(max-width:850px)').matches) {
      requestAnimationFrame(() => document.querySelector('.job-details')?.focus())
    }
  }
  const current =
    (failuresOnly ? failures : data)?.find((run) => run.id === selected) ??
    (diagnostics || failuresOnly ? failures[0] : null)
  return (
    <>
      <div className="line">
        <p>
          {repo} · {updated ? 'Updated ' + updated.toLocaleTimeString() : 'GitHub Actions'}
        </p>
        <button onClick={reload}>Refresh runs</button>
      </div>
      {error && (
        <p role="alert" className="notice">
          {error} {data && 'Showing previous results.'}
        </p>
      )}
      {!data && !error && <p>Loading workflow runs…</p>}
      {data?.length === 0 && <p>No GitHub Actions runs found.</p>}
      {!!data?.length && (
        <>
          <div className="metrics">
            {Object.entries(summarize(data)).map(([label, value]) => (
              <div key={label}>
                {label}
                <b>{value}</b>
              </div>
            ))}
          </div>
          <div className="history" aria-label="Run history, newest first">
            {data.map((run) => (
              <button
                key={run.id}
                className={failed(run) ? 'bad' : run.conclusion === 'success' ? 'good' : 'other'}
                title={run.name + ' #' + run.run_number + ' · ' + (run.conclusion || run.status)}
                aria-label={'Inspect run ' + run.run_number + ' ' + (run.conclusion || run.status)}
                onClick={() => {
                  filterFailures(false)
                  inspect(run.id)
                }}
              />
            ))}
          </div>
          <p className="caption">
            Latest {data.length} runs. Rates and durations include successes, failures and timeouts. Duration
            uses the start and last update times. Refreshes every three minutes while visible.
          </p>
          {diagnostics && (
            <p className="caption">
              The latest failure opens automatically. The server checks the first failed job locally. You
              choose whether to send evidence to AI.
            </p>
          )}
          <div className="workspace">
            <div className="glass-panel run-list">
              <div className="line">
                <h2>Recent workflows</h2>
                <button
                  className="failure-filter"
                  aria-pressed={failuresOnly}
                  onClick={() => filterFailures(!failuresOnly)}
                >
                  {failuresOnly ? 'Show all' : 'Failures (' + failures.length + ')'}
                </button>
              </div>
              {failuresOnly && !failures.length && <p>No failures in the latest {data.length} runs.</p>}
              {(failuresOnly ? failures : data).map((run) => (
                <button
                  className="run"
                  key={run.id}
                  aria-pressed={current?.id === run.id}
                  onClick={() => inspect(run.id)}
                >
                  <span className="line">
                    <strong>
                      {run.name} #{run.run_number}
                    </strong>
                    <span className={failed(run) ? 'problem' : 'state'}>{run.conclusion || run.status}</span>
                  </span>
                  <span>
                    {run.head_branch} · {new Date(run.created_at).toLocaleString()}{' '}
                    {duration(run) !== null && '· ' + duration(run) + 's'}
                  </span>
                </button>
              ))}
            </div>
            {current ? (
              <Jobs
                diagnostics={diagnostics}
                key={[current.id, current.run_attempt, current.status, current.updated_at].join('/')}
                repo={repo}
                run={current}
                repoId={repoId}
              />
            ) : (
              <div className="glass-panel">
                <h2>Job details</h2>
                <p>Choose a workflow run to inspect its runner, steps and results.</p>
              </div>
            )}
          </div>
        </>
      )}
    </>
  )
}

export default function Workflows() {
  const [repo, setRepo] = useState(initial)
  const [error, setError] = useState(false)
  return (
    <>
      <form
        className="repo-form"
        onSubmit={(e) => {
          e.preventDefault()
          const name = repositoryName(e.currentTarget.elements.repository.value)
          setError(!name)
          if (name) setRepo(name)
        }}
      >
        <label>
          Public GitHub repository
          <input name="repository" defaultValue={initial} required placeholder="owner/repository" />
        </label>
        <button>Load workflows</button>
      </form>
      {error && <p role="alert">Enter owner/repository or a GitHub repository URL.</p>}
      <Monitor key={repo} repo={repo} />
    </>
  )
}
