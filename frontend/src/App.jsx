import React, { useState, useEffect } from 'react';
import PipelineTracker from './components/PipelineTracker';
import WorkerGrid from './components/WorkerGrid';
import IntelligenceHub from './components/IntelligenceHub';
import { fetchJobs, fetchWorkers } from './services/api';

function App() {
  const [jobs, setJobs] = useState([]);
  const [workers, setWorkers] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadData = async () => {
      try {
        const [jobsData, workersData] = await Promise.all([fetchJobs(), fetchWorkers()]);
        setJobs(jobsData);
        setWorkers(workersData);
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

  if (loading) {
    return <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh', fontSize: '1.5rem' }}>Loading Dashboard...</div>;
  }

  return (
    <div className="dashboard-container">
      <header className="header">
        <h1>Jenkins Log Intelligence Engine</h1>
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--success)', animation: 'pulseGlow 2s infinite' }}></div>
            <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>Live Connection</span>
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
        <WorkerGrid workers={workers} />
      </aside>
    </div>
  );
}

export default App;
