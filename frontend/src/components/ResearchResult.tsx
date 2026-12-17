import type { Job } from '../api'

/** What a finished job produced, or why it failed. */
export default function ResearchResult({ job, onNew }: { job: Job; onNew: () => void }) {
  const newButton = (
    <button onClick={onNew} className="mt-3 rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50">
      Research something else
    </button>
  )

  if (job.status === 'failed') {
    return (
      <section className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-800">
        <p className="font-medium">The research stopped</p>
        <p className="mt-1 text-sm">{job.error}</p>
        {newButton}
      </section>
    )
  }

  const result = job.result
  if (!result) return null
  return (
    <section className="rounded-lg border border-green-200 bg-green-50 p-4">
      <p className="font-medium text-green-900">Research finished</p>
      <p className="mt-1 text-sm text-green-900">
        {result.sources} sources · {result.notes_added} notes and {result.chunks_added} page passages added to the
        knowledge base · {result.report_name ? 'report saved' : result.sources === 0 ? 'no report (no usable sources)' : 'no report'}
      </p>
      {result.summary.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-800">
          {result.summary.map((sentence, i) => (
            <li key={i}>{sentence}</li>
          ))}
        </ul>
      )}
      {newButton}
    </section>
  )
}
