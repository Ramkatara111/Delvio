import { useState } from 'react'
import type { Job, ProgressEvent } from '../api'
import { buildTimeline, currentWait, formatSeconds, liveElapsed, STAGE_LABELS, summarize } from '../progress'
import { useNow } from '../useNow'
import WaitNotice from './WaitNotice'

interface Props {
  job: Job
  events: ProgressEvent[]
}

/** The live view of a running job: progress bar, stages, and a timeline of what happened. */
export default function ResearchProgress({ job, events }: Props) {
  const summary = summarize(events)
  const timeline = buildTimeline(events)
  const running = job.status === 'queued' || job.status === 'running'
  const wait = running ? currentWait(events) : null // Gemini is busy right now (9c)

  // When the latest event arrived here: the clock counts on from it (C-041).
  const now = useNow()
  const [latest, setLatest] = useState({ count: events.length, at: now })
  if (latest.count !== events.length) setLatest({ count: events.length, at: now }) // to within a second
  const elapsed = summary ? liveElapsed(summary.elapsed, latest.at, now, running) : null

  return (
    <section className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="font-medium">{job.topic}</h2>
        <span className="shrink-0 text-sm text-slate-500 dark:text-slate-400">{elapsed === null ? '' : formatSeconds(elapsed)}</span>
      </div>

      {running && (
        <>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            {summary
              ? `Stage ${summary.stageNumber} of ${summary.stages}: ${summary.stageLabel}${summary.stepText ? ` · ${summary.stepText}` : ''}`
              : 'Starting…'}
          </p>
          {wait && (
            <div className="mt-2">
              <WaitNotice wait={wait} />
            </div>
          )}
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div className="h-full bg-blue-600 transition-all duration-500" style={{ width: `${summary?.percent ?? 2}%` }} />
          </div>
          <ol className="mt-3 flex flex-wrap gap-2 text-xs">
            {Object.entries(STAGE_LABELS).map(([stage, label], index) => {
              const number = index + 1
              const look =
                !summary || number > summary.stageNumber
                  ? 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400'
                  : number === summary.stageNumber
                    ? 'bg-blue-100 dark:bg-blue-900/40 text-blue-800 dark:text-blue-300'
                    : 'bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300'
              return (
                <li key={stage} className={`rounded-full px-2.5 py-1 ${look}`}>
                  {number}. {label}
                </li>
              )
            })}
          </ol>
        </>
      )}

      <ol className="mt-4 max-h-80 space-y-2 overflow-y-auto text-sm">
        {timeline.map((entry, index) => (
          <li key={index} className={entry.kind === 'stage' ? 'font-medium text-slate-800 dark:text-slate-200' : 'pl-3 text-slate-700 dark:text-slate-300'}>
            {entry.title}
            {entry.details.length > 0 && (
              <ul className="mt-0.5 pl-4 text-xs text-slate-500 dark:text-slate-400">
                {entry.details.map((detail, i) => (
                  <li key={i}>{detail}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}
