import type { Job } from '../api'
import { count } from '../library'

/** What a finished job produced, or why it failed. */
interface Props {
  job: Job
  onNew: () => void
  onOpenReport?: (name: string) => void
}

export default function ResearchResult({ job, onNew, onOpenReport }: Props) {
  const newButton = (
    <button onClick={onNew} className="mt-3 rounded-md border border-slate-300 dark:border-slate-600 px-3 py-1.5 text-sm hover:bg-slate-50 dark:hover:bg-slate-800/50">
      Research something else
    </button>
  )

  if (job.status === 'failed') {
    return (
      <section className="rounded-lg border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-red-800 dark:text-red-300">
        <p className="font-medium">The research stopped</p>
        <p className="mt-1 text-sm">{job.error}</p>
        {newButton}
      </section>
    )
  }

  const result = job.result
  if (!result) return null
  return (
    <section className="rounded-lg border border-green-200 dark:border-green-900 bg-green-50 dark:bg-green-950/40 p-4">
      <p className="font-medium text-green-900 dark:text-green-200">Research finished</p>
      <p className="mt-1 text-sm text-green-900 dark:text-green-200">
        {count(result.sources, 'source')} · {result.notes_added} notes and {result.chunks_added} page passages added to the
        knowledge base · {result.report_name ? 'report saved' : result.sources === 0 ? 'no report (no usable sources)' : 'no report'}
      </p>
      {result.cost && <p className="mt-1 text-xs text-green-800 dark:text-green-300">Cost: {result.cost} (free quota)</p>}
      {result.summary.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-800 dark:text-slate-200">
          {result.summary.map((sentence, i) => (
            <li key={i}>{sentence}</li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        {result.report_name && onOpenReport && (
          <button
            onClick={() => onOpenReport(result.report_name!)}
            className="mt-3 rounded-md bg-green-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-green-800"
          >
            Open the report
          </button>
        )}
        {newButton}
      </div>
    </section>
  )
}
