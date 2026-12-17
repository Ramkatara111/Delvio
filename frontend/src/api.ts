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
