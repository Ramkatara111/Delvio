// Talking to the agent's web server (research_agent/api, Phase 6b).
// Every call to the server goes through this file, like llm.py on the Python side.

/** Where the server runs. Empty = this website's own address: Vite passes /api/... on to
 *  `.\agent serve` (vite.config.ts), so the login cookie travels with every call (9d, D-094).
 *  Can be changed in frontend/.env.local. */
export const API_URL: string = import.meta.env.VITE_API_URL ?? ''

/** Every call sends the login cookie (needed when API_URL is another address). */
const WITH_LOGIN: RequestInit = { credentials: 'include' }

/** Sent with every call: on the public site, ngrok's free plan shows browsers a warning
 *  page first, and would show it to our own calls too; this header lets them through (D-099).
 *  Elsewhere it does nothing. */
export const TUNNEL_HEADERS: Record<string, string> = { 'ngrok-skip-browser-warning': '1' }

/** Called when the server says "Please log in." (401): the page shows the login screen. */
let whenLoggedOut: (() => void) | null = null
export function onLoggedOut(handler: (() => void) | null): void {
  whenLoggedOut = handler
}

/** A failed call, with a message a person can read. */
export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** GET or POST `path` and return the JSON answer; throws ApiError. */
export async function request<T>(path: string, body?: unknown, method?: 'DELETE' | 'PATCH'): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...WITH_LOGIN,
      method: method ?? (body === undefined ? 'GET' : 'POST'),
      headers: body === undefined ? TUNNEL_HEADERS : { ...TUNNEL_HEADERS, 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw cantReachServer()
  }
  if (!response.ok) throw await failure(response)
  if (response.status === 204) return undefined as T // e.g. log out: no answer body
  return (await response.json()) as T
}

/** The browser gives no details when fetch fails: the server is off, or it refused this page (CORS). */
function cantReachServer(): ApiError {
  const where = API_URL ? ` at ${API_URL}` : ''
  return new ApiError(`Can't reach the agent's server${where}. Is it running? Start it with .\\agent serve`, 0)
}

/** An error answer from the server, in plain words. */
async function failure(response: Response): Promise<ApiError> {
  const data = await response.json().catch(() => ({}))
  // Logged out (session ended or expired): back to the login screen. Not for a wrong
  // password, which is also 401 but comes from the login form itself.
  if (response.status === 401 && !response.url.includes('/api/auth/')) whenLoggedOut?.()
  return new ApiError(errorMessage(response.status, data), response.status)
}

/** A server error as a sentence for people, not "409: ..." (the status stays in ApiError.status). */
export function errorMessage(status: number, data: { detail?: unknown }): string {
  const detail = data?.detail
  if (Array.isArray(detail)) {
    // FastAPI's checks on the request (422): [{loc: ["body", "topic"], msg: "String should have..."}]
    return detail
      .map((problem: { loc?: unknown[]; msg?: string }) => `${String(problem.loc?.at(-1) ?? 'input')}: ${problem.msg ?? 'not valid'}`)
      .join('; ')
  }
  const text = typeof detail === 'string' && detail ? detail.charAt(0).toUpperCase() + detail.slice(1) : ''
  if (status === 409) return `Only one research can run at a time. ${text}`.trim()
  if (status === 503 && text) return text // e.g. "GEMINI_API_KEY is not set. Open ...\.env ..."
  // 502/504 come from Vite's proxy, not from our server: it isn't running (our server never sends them).
  if (status === 502 || status === 504) return "Can't reach the agent's server. Is it running? Start it with .\\agent serve"
  if (status >= 500) return `The agent's server had a problem (error ${status}). The newest file in logs/ has the details.`
  return text || `The server answered with error ${status}.`
}

// --- What the server sends (the same fields as the Python code) ---------------------------

export interface Health {
  status: string
  max_questions: number // the research size limits, from config / settings.toml (D-076)
  max_pages: number
}

/** One saved research, from GET /api/topics (api/library.py). */
export interface TopicSummary {
  number: number
  name: string
  topic: string // the original title
  title: string // the name it is shown with: the user's new name, or the original (D-085)
  pinned: boolean
  when: string | null
  questions: number
  sources: number
  reports: string[]
  latest_report: string | null
}

export const getHealth = () => request<Health>('/api/health')

// --- Accounts (/api/auth/..., 9d, D-094) ------------------------------------------------------

/** The logged-in user. */
export interface Me {
  username: string
}

/** Who is logged in; ApiError 401 if nobody (404: a server from before accounts). */
export const getMe = () => request<Me>('/api/auth/me')
export const logIn = (username: string, password: string) => request<Me>('/api/auth/login', { username, password })
export const signUp = (username: string, password: string) => request<Me>('/api/auth/signup', { username, password })
export const logOut = () => request<void>('/api/auth/logout', {})

// --- Daily limits per user (GET /api/limits, D-096) -------------------------------------------

export interface Allowance {
  used: number
  limit: number
  left: number
}

/** What the user has left today; null for an account without limits (the site's owner). */
export interface DailyLimits {
  research: Allowance
  question: Allowance
  resets_at: string // the next midnight Pacific time, as ISO text in UTC
}

export const getLimits = () => request<{ limits: DailyLimits | null }>('/api/limits').then((answer) => answer.limits)
/** A server from before D-085 sends no shown name or pin: use the original title, not pinned. */
export function withShownName<T extends TopicSummary>(topic: T): T {
  return { ...topic, title: topic.title ?? topic.topic, pinned: topic.pinned ?? false }
}

export const getTopics = async () => (await request<TopicSummary[]>('/api/topics')).map(withShownName)

// --- Research jobs (POST /api/research, D-059) and their live progress (D-060) -------------

/** One progress update (research_agent/progress.py ProgressEvent). */
/** A wait for a busy or rate-limited Gemini (research_agent/llm.py LLMWait.to_dict; 9c). */
export interface WaitInfo {
  reason: string // "Gemini is busy"
  seconds: number // how long the agent waits
  attempt: string // "try 2 of 3"
  until: number // when it tries again, in seconds since 1970 (like Date.now() / 1000)
  message: string // the whole sentence, as the command line prints it
}

export interface ProgressEvent {
  kind: 'stage' | 'step' | 'detail' | 'wait'
  stage: string // "plan", "research", "store", "report"
  stage_number: number
  stages: number
  message: string
  step: number
  steps: number
  elapsed: number // seconds since the job started
  wait?: WaitInfo | null // only for kind "wait"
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
  cost?: string // what the run spent, e.g. "35 Gemini calls (…), 9 web searches" (D-074)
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

/** The research size limits until the server has said its own (GET /api/health). */
export const MAX_QUESTIONS = 5
export const MAX_PAGES = 3

export interface ResearchLimits {
  maxQuestions: number
  maxPages: number
}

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

// --- Questions (POST /api/ask, D-061) -------------------------------------------------------

/** One sentence of an answer, with the numbers of its sources (qa/answer.py AnswerSentence). */
export interface AnswerSentence {
  text: string
  source_ids: number[]
  unverified: string[] // numbers not found in its sources: shown as "check"
}

export interface AnswerSource {
  id: number
  url: string
  title: string
  reliability: string
  source_type: string
  other_urls: string[]
}

/** Research the server suggests; it is only started when the user clicks (D-061). */
export interface ResearchOffer {
  kind: 'new_topic' | 'missing_answer' | 'image_topic'
  topic: string
  reason: string
  questions: number
  pages: number
}

/** Why there is no answer ("" when answered). */
export type NoAnswerReason = '' | 'nothing_relevant' | 'not_in_passages' | 'failed'

/** The reply to a question (qa/answer.py Answer + api/chat.py). */
export interface AskReply {
  question: string // standalone (a follow-up rewritten)
  asked: string // what was typed
  sentences: AnswerSentence[]
  sources: AnswerSource[]
  passages: { id: number; type: string; similarity: number }[]
  missing: string
  problems: string[]
  best_similarity: number
  reason: NoAnswerReason
  answered: boolean
  conversation_id: string
  turn: number
  route: { action: 'research' | 'answer'; reason: string }
  offer: ResearchOffer | null
}

/**
 * Ask a question; pass the conversation_id of the last reply for follow-ups.
 * `onWait` hears about every wait for a busy Gemini while the answer is on its way (9c):
 * the server sends one line of JSON per wait, then the reply (api/chat.py stream_answer).
 */
export async function askQuestion(
  question: string,
  conversationId?: string,
  onWait?: (wait: WaitInfo) => void,
): Promise<AskReply> {
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/ask`, {
      ...WITH_LOGIN,
      method: 'POST',
      headers: { ...TUNNEL_HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, conversation_id: conversationId ?? null, stream: true }),
    })
  } catch {
    throw cantReachServer()
  }
  if (!response.ok) throw await failure(response)
  // A server from before 9c ignores "stream" and sends the reply as plain JSON.
  if (!response.headers.get('Content-Type')?.includes('ndjson')) return (await response.json()) as AskReply
  return readStreamedReply<AskReply>(response, onWait)
}

/** The reply to a question about a photo (qa/image.py ImageAnswer, 9f, D-093). */
export interface ImageReply {
  question: string
  answer: string // from the picture: no web sources
  research_topic: string
  failed: boolean // Gemini couldn't answer right now
  answered: boolean
  offer: ResearchOffer | null // research the photo's topic, only on a click
}

/** Ask about a photo (base64 text from `readAsBase64`); 1 Gemini call. `onWait` as for askQuestion. */
export async function askAboutImage(question: string, image: string, onWait?: (wait: WaitInfo) => void): Promise<ImageReply> {
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/ask-image`, {
      ...WITH_LOGIN,
      method: 'POST',
      headers: { ...TUNNEL_HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, image, stream: true }),
    })
  } catch {
    throw cantReachServer()
  }
  if (response.status === 404) throw new ApiError('This server is older than photo questions: restart .\\agent serve.', 404)
  if (!response.ok) throw await failure(response)
  return readStreamedReply<ImageReply>(response, onWait)
}

/** Read a streamed reply: a line per wait for Gemini, then the reply or an error (9c). */
async function readStreamedReply<T>(response: Response, onWait?: (wait: WaitInfo) => void): Promise<T> {
  for await (const line of jsonLines(response)) {
    if (line.type === 'wait') onWait?.(line as WaitInfo)
    else if (line.type === 'reply') return line.reply as T
    else if (line.type === 'error') throw new ApiError(errorMessage(line.status, { detail: line.detail }), line.status)
  }
  throw new ApiError('The server stopped before answering. Try again.', 0)
}

/** Split the text received so far into whole lines, and the unfinished rest (it may still grow). */
export function splitLines(text: string): { lines: string[]; rest: string } {
  const parts = text.split('\n')
  const rest = parts.pop() ?? ''
  return { lines: parts.filter((line) => line.trim() !== ''), rest }
}

/** Read a streamed reply line by line as it arrives, each line one JSON object ("NDJSON"). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
async function* jsonLines(response: Response): AsyncGenerator<any> {
  if (!response.body) {
    for (const line of splitLines(await response.text() + '\n').lines) yield JSON.parse(line)
    return
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const { lines, rest } = splitLines(done ? buffer + '\n' : buffer)
    buffer = rest
    for (const line of lines) yield JSON.parse(line)
    if (done) return
  }
}

// --- One saved research in detail (GET /api/topics/{name}, D-062) ----------------------------

/** A source of a saved research run (agent/researcher.py Source). */
export interface RunSource {
  id: number
  url: string
  title: string
  source_type: string
  reliability: string
  kind: string // "html" or "pdf"
  published_date: string
  fetched_at: string
  notes_count: number
}

export interface TopicDetails extends TopicSummary {
  sub_questions: { question: string; sources: number; stop_reason: string }[]
  source_list: RunSource[]
}

/** All research jobs since the server started (without their events). */
export const listJobs = () => request<Job[]>('/api/research')

export const getTopic = async (name: string) =>
  withShownName(await request<TopicDetails>(`/api/topics/${encodeURIComponent(name)}`))

/** What DELETE /api/topics/{name} removed and kept (D-084). */
export interface DeleteSummary {
  name: string
  topic: string
  reports: string[]
  notes_removed: number
  passages_removed: number
  items_kept: number
  pages_removed: number
  pages_kept: number
}

/** Delete one saved research for good: its run, reports, saved pages and knowledge-base notes. */
/** Rename and/or pin a saved research: only how it is shown changes (D-085). */
export const updateTopic = (name: string, change: { title?: string; pinned?: boolean }) =>
  request<TopicSummary>(`/api/topics/${encodeURIComponent(name)}`, change, 'PATCH')

/** The longest name a research may be given (the server's TITLE_MAX_CHARS). */
export const TITLE_MAX_CHARS = 120

export const deleteTopic = (name: string) =>
  request<DeleteSummary>(`/api/topics/${encodeURIComponent(name)}`, undefined, 'DELETE')
