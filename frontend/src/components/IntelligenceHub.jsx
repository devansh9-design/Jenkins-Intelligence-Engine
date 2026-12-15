
const IntelligenceHub = ({ failedJobs }) => {
  if (!failedJobs || failedJobs.length === 0) {
    return (
      <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
        <h2>Intelligence Hub</h2>
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)' }}>
          No failed jobs to analyze.
        </div>
      </div>
    );
  }

  // Just show the most recent failure for the intelligence hub
  const activeJob = failedJobs[0];

  return (
    <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h2>Intelligence Hub</h2>
        <span className="status-badge status-failed">Failed: {activeJob.job_name}</span>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,260px),1fr))', gap: '1rem', flex: 1, minHeight: 0 }}>
        {/* Log Viewer */}
        <div style={{ display: 'flex', flexDirection: 'column', background: 'var(--bg-color)', borderRadius: '8px', border: '1px solid var(--border-color)', overflow: 'hidden' }}>
          <div style={{ padding: '0.5rem 1rem', background: 'var(--bg-glass)', borderBottom: '1px solid var(--border-color)', fontSize: '0.8rem', fontWeight: 600 }}>
            Extracted Error Log
          </div>
          <pre style={{ padding: '1rem', overflow: 'auto', fontSize: '0.8rem', color: '#f87171', margin: 0, flex: 1, whiteSpace: 'pre-wrap' }}>
            {activeJob.log_output || "No log output available."}
          </pre>
        </div>

        {/* AI Analysis */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowY: 'auto' }}>
          <div style={{ background: 'var(--bg-glass-hover)', padding: '1rem', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
            <h3 style={{ color: 'var(--accent-color)', marginBottom: '0.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span>🧠</span> Root Cause Analysis
            </h3>
            <p>{activeJob.ai_analysis?.root_cause || "Analysis pending or unavailable."}</p>
            {activeJob.failure_tag && (
              <div style={{ marginTop: '0.5rem' }}>
                <span style={{ fontSize: '0.75rem', background: 'rgba(255,255,255,0.1)', padding: '0.2rem 0.5rem', borderRadius: '4px' }}>
                  Tag: {activeJob.failure_tag}
                </span>
              </div>
            )}
          </div>

          <div style={{ background: 'rgba(16, 185, 129, 0.05)', padding: '1rem', borderRadius: '8px', border: '1px solid rgba(16, 185, 129, 0.2)' }}>
            <h3 style={{ color: 'var(--success)', marginBottom: '0.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span>💡</span> Suggested Fix
            </h3>
            <p>{activeJob.ai_analysis?.suggested_fix || "No fix suggested yet."}</p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default IntelligenceHub;
