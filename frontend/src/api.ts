// Talking to the agent's web server (research_agent/api, Phase 6b).
// Every call to the server goes through this file, like llm.py on the Python side.

/** Where the server runs: `.\agent serve` (127.0.0.1:8000). Can be changed in frontend/.env.local. */
export const API_URL: string = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

/** A failed call, with a message a person can read. */
export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** GET or POST `path` and return the JSON answer; throws ApiError. */
export async function request<T>(path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    // The browser gives no details here: the server is off, or it refused this page (CORS).
    throw new ApiError(`Can't reach the agent's server at ${API_URL}. Is it running? Start it with .\\agent serve`, 0)
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const detail = typeof data.detail === 'string' ? data.detail : response.statusText
    throw new ApiError(`${response.status}: ${detail}`, response.status)
  }
  return (await response.json()) as T
}

// --- What the server sends (the same fields as the Python code) ---------------------------

export interface Health {
  status: string
}

/** One saved research, from GET /api/topics (api/library.py). */
export interface TopicSummary {
  number: number
  name: string
  topic: string
  when: string | null
  questions: number
  sources: number
  reports: string[]
  latest_report: string | null
}

export const getHealth = () => request<Health>('/api/health')
export const getTopics = () => request<TopicSummary[]>('/api/topics')

// --- Research jobs (POST /api/research, D-059) and their live progress (D-060) -------------

/** One progress update (research_agent/progress.py ProgressEvent). */
export interface ProgressEvent {
  kind: 'stage' | 'step' | 'detail'
  stage: string // "plan", "research", "store", "report"
  stage_number: number
  stages: number
  message: string
  step: number
  steps: number
  elapsed: number // seconds since the job started
}

/** What a finished job gives back (api/app.py make_research_runner). */
export interface ResearchResult {
  topic: string
  run_name: string
  sources: number
  notes_added: number
  chunks_added: number
  report_name: string | null
  summary: string[]
}

export type JobStatus = 'queued' | 'running' | 'done' | 'failed'

/** A research job (api/jobs.py Job.to_dict). */
export interface Job {
  id: string
  topic: string
  questions: number
  pages: number
  status: JobStatus
  error: string
  started: string
  finished: string
  event_count: number
  events: ProgressEvent[]
  result: ResearchResult | null
}

/** The most the server accepts (config.PLAN_MAX_QUESTIONS / RESEARCH_PAGES_PER_QUESTION). */
export const MAX_QUESTIONS = 5
export const MAX_PAGES = 3

/** Start research; the server answers at once with the job (409 if another one is running). */
export const startResearch = (topic: string, questions: number, pages: number) =>
  request<Job>('/api/research', { topic, questions, pages })

/** The address of a job's live progress stream (Server-Sent Events), from event number `since` on. */
export const researchEventsUrl = (jobId: string, since = 0) =>
  `${API_URL}/api/research/${encodeURIComponent(jobId)}/events?since=${since}`

// --- Saved reports (GET /api/reports/{name}, D-062) -----------------------------------------

/** A saved report: its Markdown and the research it came from. */
export interface Report {
  name: string
  run_name: string | null
  markdown: string
}

export const getReport = (name: string) => request<Report>(`/api/reports/${encodeURIComponent(name)}`)
