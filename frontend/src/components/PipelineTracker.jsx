import React from 'react';

const PipelineTracker = ({ jobs }) => {
  return (
    <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
      <h2>Pipeline Tracker</h2>
      <div className="job-list" style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowY: 'auto' }}>
        {jobs.map(job => (
          <div key={job.id} className="job-card" style={{
            background: 'var(--bg-glass-hover)',
            padding: '1rem',
            borderRadius: '8px',
            borderLeft: `4px solid ${
              job.status === 'success' ? 'var(--success)' :
              job.status === 'failed' ? 'var(--error)' :
              job.status === 'in_progress' ? 'var(--accent-color)' : '#9ca3af'
            }`,
            animation: 'slideIn 0.3s ease-out forwards'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
              <div style={{ fontWeight: 600 }}>{job.job_name} <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginLeft: '0.5rem' }}>({job.language})</span></div>
              <span className={`status-badge status-${job.status}`}>{job.status}</span>
            </div>
            
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
              <span>Stage: {job.stage}</span>
              <span>ID: #{job.id}</span>
            </div>
            
            <div className="progress-container">
              <div className={`progress-bar stage-${job.status === 'queued' ? 'pending' : job.status === 'success' || job.status === 'failed' ? 'done' : job.stage} ${job.status === 'success' || job.status === 'failed' ? `status-${job.status}` : ''}`}></div>
            </div>
          </div>
        ))}
        {jobs.length === 0 && <p style={{ textAlign: 'center', marginTop: '2rem' }}>No jobs in pipeline.</p>}
      </div>
    </div>
  );
};

export default PipelineTracker;
