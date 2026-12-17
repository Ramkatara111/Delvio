// A React "hook": everything about one research job, from starting it to its last event.
import { useEffect, useRef, useState } from 'react'
import { startResearch, researchEventsUrl, type Job, type ProgressEvent } from './api'

export interface ResearchJobState {
  job: Job | null // the job as the server last described it
  events: ProgressEvent[] // its progress so far
  error: string // a problem starting it or following it
  starting: boolean
  start: (topic: string, questions: number, pages: number) => Promise<void>
  reset: () => void
}

/** Start research and follow its live progress (Server-Sent Events, D-060). */
export function useResearchJob(onFinished?: (job: Job) => void): ResearchJobState {
  const [job, setJob] = useState<Job | null>(null)
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const [error, setError] = useState('')
  const [starting, setStarting] = useState(false)
  // How many events the start answer already contained: the stream continues after them,
  // so none is shown twice (a bug the first browser test found).
  const [streamFrom, setStreamFrom] = useState(0)
  // The latest onFinished, kept up to date after each render (refs are only read in callbacks).
  const finished = useRef(onFinished)
  useEffect(() => {
    finished.current = onFinished
  })

  // While a job runs, keep a stream open to it. The browser's EventSource reconnects by
  // itself after a short break and sends Last-Event-ID, so no event is shown twice.
  const jobId = job?.id
  const running = job?.status === 'queued' || job?.status === 'running'
  useEffect(() => {
    if (!jobId || !running) return
    const source = new EventSource(researchEventsUrl(jobId, streamFrom))
    source.addEventListener('progress', (message) => {
      const event = JSON.parse((message as MessageEvent).data) as ProgressEvent
      setEvents((previous) => [...previous, event])
    })
    source.addEventListener('end', (message) => {
      const final = JSON.parse((message as MessageEvent).data) as Job
      source.close()
      setJob(final)
      finished.current?.(final)
    })
    source.onerror = () => {
      // CLOSED = the browser gave up (e.g. the server was restarted and forgot the job).
      if (source.readyState === EventSource.CLOSED) setError('Lost the connection to the server.')
    }
    return () => source.close()
  }, [jobId, running, streamFrom])

  async function start(topic: string, questions: number, pages: number) {
    setStarting(true)
    setError('')
    setEvents([])
    try {
      const started = await startResearch(topic, questions, pages)
      setEvents(started.events)
      setStreamFrom(started.event_count)
      setJob(started)
      if (started.status === 'done' || started.status === 'failed') finished.current?.(started)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem))
    } finally {
      setStarting(false)
    }
  }

  function reset() {
    setJob(null)
    setEvents([])
    setError('')
  }

  return { job, events, error, starting, start, reset }
}
