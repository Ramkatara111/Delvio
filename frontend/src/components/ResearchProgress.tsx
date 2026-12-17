import type { Job, ProgressEvent } from '../api'
import { buildTimeline, formatSeconds, STAGE_LABELS, summarize } from '../progress'

interface Props {
  job: Job
  events: ProgressEvent[]
}

/** The live view of a running job: progress bar, stages, and a timeline of what happened. */
export default function ResearchProgress({ job, events }: Props) {
  const summary = summarize(events)
  const timeline = buildTimeline(events)
  const running = job.status === 'queued' || job.status === 'running'

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="font-medium">{job.topic}</h2>
        <span className="shrink-0 text-sm text-slate-500">{summary ? formatSeconds(summary.elapsed) : ''}</span>
      </div>

      {running && (
        <>
          <p className="mt-1 text-sm text-slate-600">
            {summary
              ? `Stage ${summary.stageNumber} of ${summary.stages}: ${summary.stageLabel}${summary.stepText ? ` · ${summary.stepText}` : ''}`
              : 'Starting…'}
          </p>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full bg-blue-600 transition-all duration-500" style={{ width: `${summary?.percent ?? 2}%` }} />
          </div>
          <ol className="mt-3 flex flex-wrap gap-2 text-xs">
            {Object.entries(STAGE_LABELS).map(([stage, label], index) => {
              const number = index + 1
              const look =
                !summary || number > summary.stageNumber
                  ? 'bg-slate-100 text-slate-500'
                  : number === summary.stageNumber
                    ? 'bg-blue-100 text-blue-800'
                    : 'bg-green-100 text-green-800'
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
          <li key={index} className={entry.kind === 'stage' ? 'font-medium text-slate-800' : 'pl-3 text-slate-700'}>
            {entry.title}
            {entry.details.length > 0 && (
              <ul className="mt-0.5 pl-4 text-xs text-slate-500">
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
