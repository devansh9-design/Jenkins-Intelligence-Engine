import React from 'react';

const WorkerGrid = ({ workers }) => {
  return (
    <div className="glass-panel side-panel">
      <h2>Worker Nodes</h2>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        {workers.map(worker => (
          <div key={worker.id} style={{
            background: 'var(--bg-glass-hover)',
            padding: '1rem',
            borderRadius: '8px',
            border: `1px solid ${worker.status === 'busy' ? 'var(--accent-glow)' : 'var(--border-color)'}`,
            position: 'relative',
            overflow: 'hidden'
          }}>
            {/* Background load indicator */}
            <div style={{
              position: 'absolute',
              bottom: 0, left: 0, right: 0,
              height: `${worker.cpu_load}%`,
              background: 'linear-gradient(to top, rgba(59, 130, 246, 0.1), transparent)',
              zIndex: 0,
              transition: 'height 1s ease-in-out'
            }}></div>

            <div style={{ position: 'relative', zIndex: 1 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                <strong style={{ fontSize: '1rem' }}>{worker.name}</strong>
                <span className={`status-badge ${worker.status === 'busy' ? 'status-in_progress' : 'status-queued'}`}>
                  {worker.status}
                </span>
              </div>
              
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
                <span>Spec: {worker.specialization}</span>
                {worker.current_job_id && <span>Job: #{worker.current_job_id}</span>}
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', fontSize: '0.75rem' }}>
                <div>
                  <div style={{ color: 'var(--text-secondary)', marginBottom: '2px' }}>CPU: {worker.cpu_load}%</div>
                  <div style={{ width: '100%', height: '4px', background: 'var(--bg-glass)', borderRadius: '2px' }}>
                    <div style={{ width: `${worker.cpu_load}%`, height: '100%', background: worker.cpu_load > 80 ? 'var(--error)' : 'var(--accent-color)', borderRadius: '2px', transition: 'width 0.5s' }}></div>
                  </div>
                </div>
                <div>
                  <div style={{ color: 'var(--text-secondary)', marginBottom: '2px' }}>MEM: {worker.memory_load}%</div>
                  <div style={{ width: '100%', height: '4px', background: 'var(--bg-glass)', borderRadius: '2px' }}>
                    <div style={{ width: `${worker.memory_load}%`, height: '100%', background: worker.memory_load > 80 ? 'var(--warning)' : 'var(--success)', borderRadius: '2px', transition: 'width 0.5s' }}></div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default WorkerGrid;
