import { useEffect, useState } from 'react'
import { endpoints, request } from './api'

// Independent loops keep a slow endpoint from holding up the others. Only one
// request per resource can be in flight. Cancellation also covers manual retries.
export function useDashboard() {
  const [resources, setResources] = useState({})
  const [version, setVersion] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timers = {}
    for (const [key, [, path]] of Object.entries(endpoints)) {
      async function poll() {
        let value
        try {
          const data = await request(path, controller.signal)
          if (key === 'status' ? typeof data?.simulation_mode !== 'boolean' : !Array.isArray(data)) {
            throw new Error('Unexpected API response')
          }
          value = { data, time: Date.now(), error: false }
        } catch {
          value = { error: true }
        }
        if (controller.signal.aborted) return
        setResources((prev) => ({ ...prev, [key]: { ...prev[key], ...value } }))
        timers[key] = setTimeout(poll, 3000)
      }
      poll()
    }
    return () => {
      controller.abort()
      Object.values(timers).forEach(clearTimeout)
    }
  }, [version])
  const keys = Object.keys(endpoints)
  const failed = keys.filter((key) => resources[key]?.error)
  const status =
    failed.length === keys.length
      ? 'Disconnected'
      : failed.length
        ? 'Degraded'
        : keys.every((key) => resources[key])
          ? 'Live'
          : 'Connecting'
  return { resources, status, failed, retry: () => setVersion((n) => n + 1) }
}
