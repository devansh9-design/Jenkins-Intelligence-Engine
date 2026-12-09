import { useState } from 'react';

const TAG_COLORS = {
  test_failure: '#f87171',
  dependency_error: '#fbbf24',
  lint_type_error: '#a78bfa',
  timeout: '#fb923c',
  out_of_memory: '#f472b6',
  env_issue: '#60a5fa',
  flaky_test: '#facc15',
  syntax_error: '#c084fc',
  build_failure: '#f87171',
};

const STATUS_LABELS = {
  received: 'Queued',
  fetching: 'Fetching logs',
  analysed: 'Analysed',
  error: 'Error',
};

const chip = (color) => ({
  fontSize: '0.7rem',
  padding: '0.15rem 0.5rem',
  borderRadius: '999px',
  border: `1px solid ${color}55`,
  background: `${color}1a`,
  color,
  whiteSpace: 'nowrap',
});

const mono = { fontFamily: 'monospace', fontSize: '0.75rem', color: 'var(--text-secondary)' };

const FailedJob = ({ job }) => {
  const [open, setOpen] = useState(false);
  const analysis = job.ai_analysis;
  const tagColor = TAG_COLORS[job.failure_tag] || '#9ca3af';

  return (
    <div style={{ borderTop: '1px solid var(--border-color)', paddingTop: '0.5rem', marginTop: '0.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
        <span style={{ fontWeight: 500, fontSize: '0.85rem' }}>{job.job_name || `job ${job.job_id}`}</span>
        <span style={mono}>step: {job.failed_step || 'unknown'}</span>
        {job.failure_tag && <span style={chip(tagColor)}>{job.failure_tag}</span>}
        {analysis?.confidence && (
          <span style={{ ...mono, fontSize: '0.7rem' }}>
            {analysis.provider} · {analysis.confidence} confidence
          </span>
        )}
      </div>

      {job.error_message && (
        <div style={{ fontSize: '0.75rem', color: 'var(--warning)', marginTop: '0.25rem' }}>{job.error_message}</div>
      )}

      {analysis ? (
        <div style={{ marginTop: '0.35rem' }}>
          <button
            type="button"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            style={{
              all: 'unset',
              cursor: 'pointer',
              fontSize: '0.8rem',
              color: 'var(--text-primary)',
              display: 'block',
              width: '100%',
            }}
          >
            <span style={{ color: 'var(--accent-color)', marginRight: '0.35rem' }}>{open ? '▾' : '▸'}</span>
            {open ? analysis.root_cause : `${(analysis.root_cause || '').slice(0, 140)}${(analysis.root_cause || '').length > 140 ? '…' : ''}`}
          </button>
          {open && (
            <div style={{
              marginTop: '0.5rem',
              padding: '0.6rem 0.75rem',
              borderRadius: '8px',
              background: 'rgba(16, 185, 129, 0.05)',
              border: '1px solid rgba(16, 185, 129, 0.2)',
              fontSize: '0.8rem',
              whiteSpace: 'pre-wrap',
            }}>
              <div style={{ color: 'var(--success)', fontWeight: 600, marginBottom: '0.25rem' }}>Suggested fix</div>
              {analysis.suggested_fix}
            </div>
          )}
        </div>
      ) : (
        !job.error_message && (
          <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
            No LLM analysis (rules only).
          </div>
        )
      )}
    </div>
  );
};

const RealCIFailures = ({ runs }) => (
  <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
      <h2 style={{ margin: 0 }}>Real CI failures</h2>
      <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>GitHub Actions · {runs.length} run(s)</span>
    </div>

    {runs.length === 0 ? (
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)', textAlign: 'center', padding: '1rem' }}>
        No failed GitHub Actions runs yet. Add a workflow_run webhook or run the backfill CLI.
      </div>
    ) : (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', overflowY: 'auto' }}>
        {runs.map((run) => (
          <div key={run.id} style={{
            padding: '0.75rem 1rem',
            borderRadius: '10px',
            background: 'var(--bg-glass-hover)',
            border: '1px solid var(--border-color)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <span style={{ fontWeight: 600, fontSize: '0.9rem' }}>{run.repo_full_name}</span>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{run.workflow_name}</span>
              <span style={mono}>⎇ {run.head_branch || '?'}</span>
              <span style={mono}>{(run.head_sha || '').slice(0, 7)}</span>
              <span style={chip(run.status === 'error' ? '#ef4444' : run.status === 'analysed' ? '#10b981' : '#f59e0b')}>
                {STATUS_LABELS[run.status] || run.status}
              </span>
              {run.html_url && (
                <a
                  href={run.html_url}
                  target="_blank"
                  rel="noreferrer"
                  style={{ marginLeft: 'auto', fontSize: '0.75rem', color: 'var(--accent-color)' }}
                >
                  View on GitHub ↗
                </a>
              )}
            </div>
            {run.error_message && run.failed_jobs.length === 0 && (
              <div style={{ fontSize: '0.75rem', color: 'var(--warning)', marginTop: '0.35rem' }}>{run.error_message}</div>
            )}
            {run.failed_jobs.map((job) => <FailedJob key={job.id} job={job} />)}
          </div>
        ))}
      </div>
    )}
  </div>
);

export default RealCIFailures;
