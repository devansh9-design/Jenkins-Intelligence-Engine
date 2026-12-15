import PipelineTracker from './PipelineTracker'
import WorkerGrid from './WorkerGrid'
import IntelligenceHub from './IntelligenceHub'

export default function Simulator({ resources }) {
  const jobs = resources.jobs?.data
  const workers = resources.workers?.data
  const queuedJobs = resources.queue?.data ?? []
  return (
    <div className="simulator">
      <div className="stack">
        {jobs ? (
          <>
            <PipelineTracker jobs={jobs} />
            <IntelligenceHub failedJobs={jobs.filter((job) => job.status === 'failed')} />
          </>
        ) : (
          <p>Waiting for build data…</p>
        )}
      </div>
      <aside className="side-panel">
        {/* Priority Queue Sidebar */}
        {queuedJobs.length > 0 && (
          <div className="glass-panel" style={{ marginBottom: '1rem' }}>
            <h2 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span>⚡</span> Priority Queue
              <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontWeight: 400 }}>
                ({queuedJobs.length} waiting)
              </span>
            </h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {queuedJobs.slice(0, 5).map((job, idx) => (
                <div
                  key={job.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                    padding: '0.5rem 0.75rem',
                    borderRadius: '8px',
                    background: idx === 0 ? 'rgba(59, 130, 246, 0.1)' : 'var(--bg-glass-hover)',
                    border: idx === 0 ? '1px solid rgba(59, 130, 246, 0.3)' : '1px solid transparent',
                    fontSize: '0.8rem',
                  }}
                >
                  <span
                    style={{
                      width: '20px',
                      height: '20px',
                      borderRadius: '50%',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      fontSize: '0.65rem',
                      fontWeight: 700,
                      background: idx === 0 ? 'var(--accent-color)' : 'rgba(255,255,255,0.1)',
                      color: idx === 0 ? '#fff' : 'var(--text-secondary)',
                      flexShrink: 0,
                    }}
                  >
                    {idx + 1}
                  </span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div
                      style={{
                        fontWeight: 500,
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {job.repo_name || job.job_name}
                    </div>
                    <div
                      style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', fontFamily: 'monospace' }}
                    >
                      ⎇ {job.branch || 'main'}
                    </div>
                  </div>
                  <span
                    className={`priority-badge ${
                      job.priority >= 70
                        ? 'priority-high'
                        : job.priority >= 40
                          ? 'priority-medium'
                          : 'priority-low'
                    }`}
                    style={{ fontSize: '0.65rem' }}
                  >
                    P{job.priority}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
        {workers ? <WorkerGrid workers={workers} /> : <p>Waiting for worker data…</p>}
      </aside>
    </div>
  )
}
