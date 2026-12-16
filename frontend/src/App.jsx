import Repositories from './components/Repositories'
import Workflows from './components/Workflows'
import { useState } from 'react'
import RealCIFailures from './components/RealCIFailures'
import Simulator from './components/Simulator'
import { exampleRuns } from './services/examples'
import { endpoints } from './services/api'
import { useDashboard } from './services/useDashboard'

const demoOnly = import.meta.env.VITE_DEMO_ONLY === 'true'
const accounts = import.meta.env.MODE === 'github'
const tabs = demoOnly
  ? ['Demo', 'Workflows', 'Benchmarks']
  : accounts
    ? ['Repositories', 'Workflows', 'Demo', 'Benchmarks']
    : ['Workflows', 'CI failures', 'Simulator', 'Demo', 'Benchmarks']

function Benchmarks() {
  return (
    <div className="workspace">
      <section className="glass-panel">
        <h2>Evaluation set</h2>
        <p>
          53 failed jobs from five held-out projects. The rule engine predicts a category. The Ollama
          assessment scores the proposed root cause by hand.
        </p>
        <p>
          38 jobs repeated two pytest failures across a test matrix. Excluding pytest, rules matched 7 of 15
          labels and Ollama identified 10 of 15 causes.
        </p>
        <a href="https://github.com/devansh9-design/Jenkins-Intelligence-Engine/blob/main/docs/DESIGN-phase1.md#measured-accuracy-held-out-december-2026">
          Read the methodology
        </a>
      </section>
      <section className="glass-panel">
        <h2>Rule matches by repository</h2>
        {Object.entries({
          pytest: [38, 38],
          prettier: [5, 5],
          flask: [1, 3],
          poetry: [1, 4],
          vite: [0, 3],
        }).map(([name, [hits, total]]) => (
          <label className="score" key={name}>
            {name}
            <progress value={hits} max={total} />
            {hits}/{total}
          </label>
        ))}
        <p>
          45 of 53 labels matched, including unknowns. All 39 explicit predictions matched, with 14
          abstentions. Ollama identified 36 of 53 causes.
        </p>
      </section>
    </div>
  )
}

function LiveView({ sim }) {
  const { resources: r, status, failed, retry } = useDashboard()
  const runs = r.runs?.data
  const jobs = r.jobs?.data
  const stats = sim
    ? [
        ['Queued', r.queue?.data?.length],
        ['Active', jobs?.filter((j) => j.status === 'in_progress').length],
        ['Passed', jobs?.filter((j) => j.status === 'success').length],
        ['Failed', jobs?.filter((j) => j.status === 'failed').length],
      ]
    : [
        ['Failed runs', runs?.length],
        ['Analysed', runs?.filter((j) => j.status === 'analysed').length],
        ['Pending', runs?.filter((j) => ['received', 'fetching'].includes(j.status)).length],
        ['Analysis errors', runs?.filter((j) => j.status === 'error').length],
      ]
  const updated = sim ? r.jobs?.time : r.runs?.time
  return (
    <>
      <div className="line">
        <p>
          {sim
            ? 'Simulated builds · Latest 30 jobs and current queue'
            : 'GitHub Actions · Latest 20 failed or timed-out runs'}
        </p>
        <span className={'health ' + status} role="status">
          {status}
          {updated && ' · Updated ' + new Date(updated).toLocaleTimeString()}
        </span>
      </div>
      {!!failed.length && (
        <div className="notice line" role="alert">
          <span>
            Unavailable: {failed.map((k) => endpoints[k][0]).join(', ')}. Showing previous data where
            available.
          </span>
          <button onClick={retry}>Retry</button>
        </div>
      )}
      {sim && (
        <p>
          Worker loads and outcomes are simulated. Automatic pushes:{' '}
          {r.status?.data ? (r.status.data.simulation_mode ? 'on' : 'off') : 'unknown'}.
        </p>
      )}
      <div className="metrics">
        {stats.map(([label, value]) => (
          <div key={label}>
            {label}
            <b>{value ?? '—'}</b>
          </div>
        ))}
      </div>
      {sim ? (
        <Simulator resources={r} />
      ) : runs ? (
        <RealCIFailures runs={runs} />
      ) : (
        <p>
          {r.runs?.error
            ? 'CI runs unavailable. Explore the demo while the API reconnects.'
            : 'Loading CI runs…'}
        </p>
      )}
    </>
  )
}

export default function App() {
  const [tab, setTab] = useState(
    () => tabs.find((t) => t.toLowerCase().replace(' ', '-') === location.hash.slice(1)) || tabs[0],
  )
  return (
    <div className="dashboard-container">
      <header className="line">
        <h1>
          <img src="/favicon.svg" alt="" width="34" height="34" />
          CI Failure Intelligence
        </h1>
        <a href="https://github.com/devansh9-design/Jenkins-Intelligence-Engine">Source on GitHub</a>
      </header>
      <nav aria-label="Dashboard">
        {tabs.map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => {
              setTab(t)
              history.replaceState(null, '', '#' + t.toLowerCase().replace(' ', '-'))
            }}
          >
            {t}
          </button>
        ))}
      </nav>
      <main className="stack">
        {tab === 'Repositories' ? (
          <Repositories
            openWorkflows={() => {
              setTab('Workflows')
              history.replaceState(null, '', '#workflows')
            }}
          />
        ) : tab === 'Workflows' ? (
          <Workflows />
        ) : tab === 'Demo' ? (
          <>
            <p>
              Interactive demo · Sample logs from test fixtures with illustrative diagnoses. Choose a run to
              inspect its failure.
            </p>
            <RealCIFailures runs={exampleRuns} example />
          </>
        ) : tab === 'Benchmarks' ? (
          <Benchmarks />
        ) : (
          <LiveView sim={tab === 'Simulator'} />
        )}
      </main>
    </div>
  )
}
