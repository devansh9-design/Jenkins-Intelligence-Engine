import { useEffect, useState } from 'react'
import { request } from '../services/api'

const states = { received: 'Queued', fetching: 'Fetching logs', analysed: 'Analysed', error: 'Error' }

function Log({ run, job, example }) {
  const [log, setLog] = useState(job.log_excerpt)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    if (example) return
    const controller = new AbortController()
    request('/ci-runs/' + run.id, controller.signal)
      .then((detail) => {
        if (!controller.signal.aborted)
          setLog(detail.failed_jobs.find((j) => j.id === job.id)?.log_excerpt || 'No excerpt recorded.')
      })
      .catch(() => {
        if (!controller.signal.aborted) setLog(null)
      })
    return () => controller.abort()
  }, [example, run.id, job.id, retry])
  return log === null ? (
    <button
      onClick={() => {
        setLog(undefined)
        setRetry((n) => n + 1)
      }}
    >
      Retry log
    </button>
  ) : (
    <pre>{log || 'Loading log…'}</pre>
  )
}

function Job({ run, job, example }) {
  const analysis = job.ai_analysis
  const [open, setOpen] = useState(example)
  return (
    <section className="job">
      <div className="line">
        <strong>{job.job_name || 'Job ' + job.job_id}</strong>
        {job.failure_tag && <span className="tag">{job.failure_tag.replaceAll('_', ' ')}</span>}
      </div>
      <p>Failed step · {job.failed_step || 'Unknown'}</p>
      {job.error_message && <p className="problem">{job.error_message}</p>}
      <button className="expand" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? '−' : '+'} {analysis?.root_cause || 'Inspect log excerpt'}
      </button>
      {open && (
        <>
          <Log run={run} job={job} example={example} />
          {analysis && (
            <div className="fix">
              <strong>Suggested fix</strong>
              <p>{analysis.suggested_fix}</p>
              <small>
                {analysis.provider}
                {analysis.confidence && ' · ' + analysis.confidence + ' confidence'}
              </small>
            </div>
          )}
        </>
      )}
    </section>
  )
}

export default function RealCIFailures({ runs, example }) {
  const [selected, select] = useState(null)
  const current = runs.find((r) => r.id === selected) || runs[0]
  if (!current)
    return (
      <div className="glass-panel">
        No failed runs received yet. Connect a GitHub Actions webhook, import recent failures with the
        backfill CLI, or explore the demo.
      </div>
    )
  return (
    <div className="workspace">
      <div className="glass-panel run-list">
        <h2>
          Failed runs <small>· {runs.length}</small>
        </h2>
        {runs.map((run) => (
          <button
            key={run.id}
            className="run"
            aria-pressed={run.id === current.id}
            onClick={() => select(run.id)}
          >
            <span className="line">
              <strong>{run.repo_full_name}</strong>
              <span className="state">{states[run.status] || run.status}</span>
            </span>
            <span>
              {run.workflow_name} · {run.head_branch || 'Unknown branch'} {run.head_sha?.slice(0, 7)}
            </span>
          </button>
        ))}
      </div>
      <article className="glass-panel">
        <div className="line">
          <h2>{current.repo_full_name}</h2>
          {current.html_url && (
            <a target="_blank" rel="noreferrer" href={current.html_url}>
              GitHub
            </a>
          )}
        </div>
        {current.error_message && <p className="problem">{current.error_message}</p>}
        {!current.failed_jobs.length && <p>{states[current.status]} · No job details available yet.</p>}
        {current.failed_jobs.map((job) => (
          <Job key={current.id + ':' + job.id} run={current} job={job} example={example} />
        ))}
      </article>
    </div>
  )
}
