import React, { useState, useEffect } from 'react';
import PipelineTracker from './components/PipelineTracker';
import WorkerGrid from './components/WorkerGrid';
import IntelligenceHub from './components/IntelligenceHub';
<<<<<<< HEAD
import { fetchJobs, fetchWorkers } from './services/api';
=======
import { fetchJobs, fetchWorkers, fetchQueuedJobs } from './services/api';
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)

function App() {
  const [jobs, setJobs] = useState([]);
  const [workers, setWorkers] = useState([]);
<<<<<<< HEAD
=======
  const [queuedJobs, setQueuedJobs] = useState([]);
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadData = async () => {
      try {
<<<<<<< HEAD
        const [jobsData, workersData] = await Promise.all([fetchJobs(), fetchWorkers()]);
        setJobs(jobsData);
        setWorkers(workersData);
=======
        const [jobsData, workersData, queueData] = await Promise.all([
          fetchJobs(),
          fetchWorkers(),
          fetchQueuedJobs(),
        ]);
        setJobs(jobsData);
        setWorkers(workersData);
        setQueuedJobs(queueData);
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
        setLoading(false);
      } catch (error) {
        console.error("Error fetching data:", error);
      }
    };

    loadData();
    const interval = setInterval(loadData, 3000); // Poll every 3 seconds
    return () => clearInterval(interval);
  }, []);

  const failedJobs = jobs.filter(j => j.status === 'failed');

<<<<<<< HEAD
=======
  // Stats for the header
  const activeCount = jobs.filter(j => j.status === 'in_progress').length;
  const successCount = jobs.filter(j => j.status === 'success').length;
  const failedCount = failedJobs.length;

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
  if (loading) {
    return <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh', fontSize: '1.5rem' }}>Loading Dashboard...</div>;
  }

  return (
    <div className="dashboard-container">
      <header className="header">
        <h1>Jenkins Log Intelligence Engine</h1>
<<<<<<< HEAD
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--success)', animation: 'pulseGlow 2s infinite' }}></div>
            <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>Live Connection</span>
=======
        <div style={{ display: 'flex', gap: '1.5rem', alignItems: 'center' }}>
          <div className="header-stat">
            <span className="header-stat-value" style={{ color: 'var(--accent-color)' }}>{queuedJobs.length}</span>
            <span className="header-stat-label">Queued</span>
          </div>
          <div className="header-stat">
            <span className="header-stat-value" style={{ color: 'var(--warning)' }}>{activeCount}</span>
            <span className="header-stat-label">Active</span>
          </div>
          <div className="header-stat">
            <span className="header-stat-value" style={{ color: 'var(--success)' }}>{successCount}</span>
            <span className="header-stat-label">Passed</span>
          </div>
          <div className="header-stat">
            <span className="header-stat-value" style={{ color: 'var(--error)' }}>{failedCount}</span>
            <span className="header-stat-label">Failed</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--success)', animation: 'pulseGlow 2s infinite' }}></div>
            <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>Live</span>
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
          </div>
        </div>
      </header>

      <main className="main-content">
        <div style={{ display: 'flex', gap: '1.5rem', flex: 1, minHeight: 0 }}>
          <PipelineTracker jobs={jobs} />
        </div>
        <div style={{ display: 'flex', gap: '1.5rem', flex: 1, minHeight: 0 }}>
          <IntelligenceHub failedJobs={failedJobs} />
        </div>
      </main>

      <aside className="side-panel">
<<<<<<< HEAD
=======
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
                <div key={job.id} style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                  padding: '0.5rem 0.75rem',
                  borderRadius: '8px',
                  background: idx === 0 ? 'rgba(59, 130, 246, 0.1)' : 'var(--bg-glass-hover)',
                  border: idx === 0 ? '1px solid rgba(59, 130, 246, 0.3)' : '1px solid transparent',
                  fontSize: '0.8rem',
                }}>
                  <span style={{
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
                  }}>
                    {idx + 1}
                  </span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {job.repo_name || job.job_name}
                    </div>
                    <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', fontFamily: 'monospace' }}>
                      ⎇ {job.branch || 'main'}
                    </div>
                  </div>
                  <span className={`priority-badge ${
                    job.priority >= 70 ? 'priority-high' :
                    job.priority >= 40 ? 'priority-medium' : 'priority-low'
                  }`} style={{ fontSize: '0.65rem' }}>
                    P{job.priority}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
        <WorkerGrid workers={workers} />
      </aside>
    </div>
  );
}

export default App;
