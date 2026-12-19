// A React "hook": everything about one research job, from starting it to its last event.
import { useEffect, useRef, useState } from 'react'
import { ApiError, listJobs, startResearch, researchEventsUrl, type Job, type ProgressEvent } from './api'
import { LOST_JOB, runningJob } from './progress'

/** The live stream: fine, briefly broken (the browser retries by itself), or gone for good. */
export type Connection = 'ok' | 'reconnecting'

export interface ResearchJobState {
  job: Job | null // the job as the server last described it
  events: ProgressEvent[] // its progress so far
  error: string // a problem starting it or following it
  notice: string // e.g. "following a research that was already running"
  connection: Connection
  starting: boolean
  start: (topic: string, questions: number, pages: number) => Promise<void>
  reset: () => void
}

/** Start research and follow its live progress (Server-Sent Events, D-060). */
export function useResearchJob(onFinished?: (job: Job) => void): ResearchJobState {
  const [job, setJob] = useState<Job | null>(null)
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [connection, setConnection] = useState<Connection>('ok')
  const [starting, setStarting] = useState(false)
  // How many events the page already has: the stream continues after them, so none is shown twice.
  const [streamFrom, setStreamFrom] = useState(0)
  // The latest onFinished, kept up to date after each render (refs are only read in callbacks).
  const finished = useRef(onFinished)
  useEffect(() => {
    finished.current = onFinished
  })

  /** Follow a job the server is already running (after a page reload, or when a start was refused). */
  function follow(running: Job, message: string) {
    setEvents([]) // the job list has no events: the stream sends them all from the start
    setStreamFrom(0)
    setJob(running)
    setNotice(message)
  }

  // When the page opens: is a research already running (started before a reload)? Then show it again.
  useEffect(() => {
    let ignore = false
    listJobs().then(
      (jobs) => {
        const running = runningJob(jobs)
        if (!ignore && running) follow(running, 'A research started earlier is still running: following it again.')
      },
      () => {}, // the server is down: App's connection check says so
    )
    return () => {
      ignore = true
    }
  }, [])

  // While a job runs, keep a stream open to it. The browser's EventSource reconnects by
  // itself after a short break and sends Last-Event-ID, so no event is shown twice.
  const jobId = job?.id
  const running = job?.status === 'queued' || job?.status === 'running'
  useEffect(() => {
    if (!jobId || !running) return
    const source = new EventSource(researchEventsUrl(jobId, streamFrom), { withCredentials: true })
    source.onopen = () => setConnection('ok')
    source.addEventListener('progress', (message) => {
      const event = JSON.parse((message as MessageEvent).data) as ProgressEvent
      setConnection('ok')
      setEvents((previous) => [...previous, event])
    })
    source.addEventListener('end', (message) => {
      const final = JSON.parse((message as MessageEvent).data) as Job
      source.close()
      setJob(final)
      finished.current?.(final)
    })
    source.onerror = () => {
      if (source.readyState === EventSource.CONNECTING) {
        setConnection('reconnecting') // the browser is trying again by itself
      } else {
        // CLOSED: the browser gave up, e.g. the restarted server no longer knows this job (404).
        setConnection('ok')
        setJob((current) => (current ? { ...current, status: 'failed', error: LOST_JOB } : current))
      }
    }
    return () => source.close()
  }, [jobId, running, streamFrom])

  async function start(topic: string, questions: number, pages: number) {
    setStarting(true)
    setError('')
    setNotice('')
    setEvents([])
    try {
      const started = await startResearch(topic, questions, pages)
      setEvents(started.events)
      setStreamFrom(started.event_count)
      setJob(started)
      if (started.status === 'done' || started.status === 'failed') finished.current?.(started)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem))
      // Refused because another research runs (409)? Show that one's progress instead.
      if (problem instanceof ApiError && problem.status === 409) {
        const other = runningJob(await listJobs().catch(() => []))
        if (other) follow(other, `Showing the research that is already running: “${other.topic}”.`)
      }
    } finally {
      setStarting(false)
    }
  }

  function reset() {
    setJob(null)
    setEvents([])
    setError('')
    setNotice('')
    setConnection('ok')
  }

  return { job, events, error, notice, connection, starting, start, reset }
}
