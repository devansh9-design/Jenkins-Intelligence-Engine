import React from 'react';

<<<<<<< HEAD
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
=======
const getPriorityInfo = (priority) => {
  if (priority >= 70) return { label: 'HIGH', className: 'priority-high', icon: '🔴' };
  if (priority >= 40) return { label: 'MED', className: 'priority-medium', icon: '🟡' };
  return { label: 'LOW', className: 'priority-low', icon: '🟢' };
};

const getRepoBadgeStyle = (repoName) => {
  const colors = {
    'Repo1': { bg: 'rgba(239, 68, 68, 0.15)', border: 'rgba(239, 68, 68, 0.4)', text: '#f87171' },
    'Repo2': { bg: 'rgba(59, 130, 246, 0.15)', border: 'rgba(59, 130, 246, 0.4)', text: '#60a5fa' },
    'Repo3': { bg: 'rgba(16, 185, 129, 0.15)', border: 'rgba(16, 185, 129, 0.4)', text: '#34d399' },
  };
  return colors[repoName] || { bg: 'rgba(156, 163, 175, 0.15)', border: 'rgba(156, 163, 175, 0.4)', text: '#9ca3af' };
};

const PipelineTracker = ({ jobs }) => {
  // Sort jobs: in_progress first, then queued by priority desc, then completed
  const sortedJobs = [...jobs].sort((a, b) => {
    const statusOrder = { in_progress: 0, queued: 1, success: 2, failed: 2 };
    const orderDiff = (statusOrder[a.status] ?? 3) - (statusOrder[b.status] ?? 3);
    if (orderDiff !== 0) return orderDiff;
    if (a.status === 'queued') return b.priority - a.priority; // higher priority first
    return 0;
  });

  return (
    <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h2 style={{ margin: 0 }}>Pipeline Tracker</h2>
        <div style={{ display: 'flex', gap: '0.5rem', fontSize: '0.7rem' }}>
          <span style={{ color: '#9ca3af' }}>🟢 Low</span>
          <span style={{ color: '#9ca3af' }}>🟡 Med</span>
          <span style={{ color: '#9ca3af' }}>🔴 High</span>
        </div>
      </div>
      <div className="job-list" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', overflowY: 'auto' }}>
        {sortedJobs.map(job => {
          const priorityInfo = getPriorityInfo(job.priority || 0);
          const repoStyle = getRepoBadgeStyle(job.repo_name);

          return (
            <div key={job.id} className="job-card" style={{
              background: 'var(--bg-glass-hover)',
              padding: '1rem',
              borderRadius: '10px',
              borderLeft: `4px solid ${
                job.status === 'success' ? 'var(--success)' :
                job.status === 'failed' ? 'var(--error)' :
                job.status === 'in_progress' ? 'var(--accent-color)' : '#9ca3af'
              }`,
              animation: 'slideIn 0.3s ease-out forwards'
            }}>
              {/* Row 1: Job name + Status */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', minWidth: 0 }}>
                  <span className={`priority-badge ${priorityInfo.className}`} title={`Priority: ${job.priority}`}>
                    {priorityInfo.icon} {job.priority}
                  </span>
                  <span style={{ fontWeight: 600, fontSize: '0.9rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {job.commit_hash ? `@${job.commit_hash}` : job.job_name}
                  </span>
                </div>
                <span className={`status-badge status-${job.status}`}>{job.status}</span>
              </div>

              {/* Row 2: Repo + Branch + Language */}
              <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', marginBottom: '0.5rem', flexWrap: 'wrap' }}>
                {job.repo_name && (
                  <span style={{
                    fontSize: '0.7rem',
                    fontWeight: 600,
                    padding: '0.15rem 0.5rem',
                    borderRadius: '4px',
                    background: repoStyle.bg,
                    border: `1px solid ${repoStyle.border}`,
                    color: repoStyle.text,
                  }}>
                    {job.repo_name}
                  </span>
                )}
                {job.branch && (
                  <span style={{
                    fontSize: '0.7rem',
                    padding: '0.15rem 0.5rem',
                    borderRadius: '4px',
                    background: 'rgba(139, 92, 246, 0.15)',
                    border: '1px solid rgba(139, 92, 246, 0.3)',
                    color: '#a78bfa',
                    fontFamily: 'monospace',
                  }}>
                    ⎇ {job.branch}
                  </span>
                )}
                <span style={{
                  fontSize: '0.65rem',
                  padding: '0.1rem 0.4rem',
                  borderRadius: '4px',
                  background: 'rgba(255,255,255,0.05)',
                  color: 'var(--text-secondary)',
                }}>
                  {job.language}
                </span>
                {job.files_changed > 0 && (
                  <span style={{
                    fontSize: '0.65rem',
                    color: 'var(--text-secondary)',
                  }}>
                    {job.files_changed} files
                  </span>
                )}
              </div>

              {/* Row 3: Stage + ID */}
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                <span>Stage: {job.stage}</span>
                <span>ID: #{job.id}</span>
              </div>
              
              {/* Progress bar */}
              <div className="progress-container">
                <div className={`progress-bar stage-${job.status === 'queued' ? 'pending' : job.status === 'success' || job.status === 'failed' ? 'done' : job.stage} ${job.status === 'success' || job.status === 'failed' ? `status-${job.status}` : ''}`}></div>
              </div>
            </div>
          );
        })}
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
        {jobs.length === 0 && <p style={{ textAlign: 'center', marginTop: '2rem' }}>No jobs in pipeline.</p>}
      </div>
    </div>
  );
};

export default PipelineTracker;
