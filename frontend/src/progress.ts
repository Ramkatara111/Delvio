// Turning a job's progress events into what the research page shows (pure logic, unit-tested).
import type { ProgressEvent, WaitInfo } from './api'

/** The names the command line uses too (research_agent/progress.py STAGE_LABELS). */
export const STAGE_LABELS: Record<string, string> = {
  plan: 'Planning',
  research: 'Researching',
  store: 'Saving to the knowledge base',
  report: 'Writing the report',
}
const STEP_WORDS: Record<string, string> = { research: 'Question', report: 'Section' }

/** One line of the timeline: a stage or a step, with the details that came after it. */
export interface TimelineEntry {
  kind: 'stage' | 'step'
  stage: string
  title: string
  details: string[]
  elapsed: number
}

/** Where the job is now. */
export interface ProgressSummary {
  stageLabel: string // "Researching"
  stageNumber: number // 2 ...
  stages: number // ... of 4
  stepText: string // "Question 2 of 5" ("" when the stage has no steps yet)
  percent: number // 0-100, a rough guide: equal parts per stage, split by its steps
  elapsed: number
}

/** Group the events into stages and steps, each with its details. */
export function buildTimeline(events: ProgressEvent[]): TimelineEntry[] {
  const timeline: TimelineEntry[] = []
  for (const event of events) {
    if (event.kind === 'detail' || event.kind === 'wait') {
      const last = timeline[timeline.length - 1]
      if (last) last.details.push(event.message)
      else timeline.push({ kind: 'stage', stage: event.stage, title: event.message, details: [], elapsed: event.elapsed })
      continue
    }
    const title =
      event.kind === 'step'
        ? `${STEP_WORDS[event.stage] ?? 'Step'} ${event.step}/${event.steps}: ${event.message}`
        : event.message
    timeline.push({ kind: event.kind === 'step' ? 'step' : 'stage', stage: event.stage, title, details: [], elapsed: event.elapsed })
  }
  return timeline
}

/** The current stage, step and a rough percentage, from the latest event. */
export function summarize(events: ProgressEvent[]): ProgressSummary | null {
  const last = events[events.length - 1]
  if (!last || last.stage_number === 0) return null
  const stepWord = STEP_WORDS[last.stage] ?? 'Step'
  const stepText = last.steps > 0 && last.step > 0 ? `${stepWord} ${last.step} of ${last.steps}` : ''
  // A step that has started counts as half done, so the bar moves when it starts.
  const withinStage = last.steps > 0 && last.step > 0 ? (last.step - 0.5) / last.steps : 0
  const percent = Math.round(((last.stage_number - 1 + withinStage) / last.stages) * 100)
  return {
    stageLabel: STAGE_LABELS[last.stage] ?? last.stage,
    stageNumber: last.stage_number,
    stages: last.stages,
    stepText,
    percent: Math.min(100, Math.max(0, percent)),
    elapsed: last.elapsed,
  }
}

/** "75 s" or "3 min 05 s". */
export function formatSeconds(seconds: number): string {
  const total = Math.round(seconds)
  if (total < 60) return `${total} s`
  return `${Math.floor(total / 60)} min ${String(total % 60).padStart(2, '0')} s`
}

/** The research the server is still working on (queued or running), if any. */
export function runningJob<T extends { status: string }>(jobs: T[]): T | null {
  return jobs.find((job) => job.status === 'queued' || job.status === 'running') ?? null
}

/** What the page says when the live stream to the server breaks off (D-071). */
export const LOST_JOB =
  "Lost contact with this research: the agent's server was probably stopped or restarted, which ends a running research. Anything it had already saved is in the sidebar."

/** The wait going on right now, if the latest event is a wait for Gemini (9c). */
export function currentWait(events: ProgressEvent[]): WaitInfo | null {
  const last = events[events.length - 1]
  return last?.kind === 'wait' && last.wait ? last.wait : null
}

/** "Gemini is busy, waiting… retrying in 14 s (try 2 of 3)", counting down to `wait.until`. */
export function waitText(wait: WaitInfo, nowSeconds: number): string {
  const left = Math.ceil(wait.until - nowSeconds)
  if (left > 0) return `${wait.reason}, waiting… retrying in ${left} s (${wait.attempt})`
  return `${wait.reason}: trying again now (${wait.attempt})…`
}

/**
 * The time shown while a job runs (C-041): the last event's time plus the seconds since it
 * arrived here, so the clock keeps going through a long step without messages. Measured
 * from this page's own clock, so a visitor's clock that is wrong doesn't matter.
 */
export function liveElapsed(lastElapsed: number, receivedAt: number, now: number, running: boolean): number {
  return running ? lastElapsed + Math.max(0, now - receivedAt) : lastElapsed
}

