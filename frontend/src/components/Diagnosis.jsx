import { useEffect, useState } from 'react'

export default function Diagnosis({ repoId, jobId, automatic }) {
  const [request, start] = useState(automatic ? { ai: false } : null)
  const [result, show] = useState(null)
  useEffect(() => {
    if (!request) return
    const controller = new AbortController()
    async function load() {
      try {
        const r = await fetch(
          '/api/v1/account/repositories/' + repoId + '/jobs/' + jobId + '/diagnosis?ai=' + request.ai,
          { method: 'POST', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(35000)]) },
        )
        const body = await r.json()
        if (!controller.signal.aborted)
          show(r.ok ? { ...body, unavailable: request.ai && !body.ai } : { error: body.detail })
      } catch {
        if (!controller.signal.aborted)
          show({ error: 'Could not load the diagnosis. Check your connection and retry.' })
      }
    }
    const timer = setTimeout(load, 0)
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [request, repoId, jobId])
  const retry = (
    <button
      onClick={() => {
        show(null)
        start({ ai: false })
      }}
    >
      Analyze failure
    </button>
  )
  if (!request) return retry
  if (!result) return <p role="status">Analyzing failed job…</p>
  if (result.error)
    return (
      <p role="alert">
        {String(result.error)} {retry}
      </p>
    )
  return (
    <aside className="diagnosis">
      <div className="line">
        <strong>{result.category.replaceAll('_', ' ')}</strong>
        <small>{result.method}</small>
      </div>
      {result.evidence.length > 0 && <pre>{result.evidence.join('\n')}</pre>}
      <p>{result.fix}</p>
      {result.ai ? (
        <>
          <h3>AI suggestion · Groq</h3>
          <p>{result.ai.root_cause}</p>
          <p>{result.ai.suggested_fix}</p>
        </>
      ) : (
        result.ai_available && (
          <>
            {result.unavailable && <p>AI unavailable. Local analysis is shown.</p>}
            <button
              onClick={() => {
                show(null)
                start({ ai: true })
              }}
            >
              Send displayed evidence to Groq for AI analysis
            </button>
          </>
        )
      )}
    </aside>
  )
}
