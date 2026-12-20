import type { ResearchJobState } from '../useResearchJob'
import ReportView from './ReportView'
import ResearchProgress from './ResearchProgress'
import ResearchResult from './ResearchResult'

interface Props {
  research: ResearchJobState // owned by App, so the chat page can start research too
}

/**
 * A research after it was sent from the input box (9e): its live progress while it
 * runs; once it has finished, a short result, the progress folded away, and the
 * report itself right below, in the main area.
 */
export default function ResearchPage({ research }: Props) {
  const { job } = research
  const ended = job?.status === 'done' || job?.status === 'failed'
  const report = job?.status === 'done' ? job.result?.report_name : null

  return (
    <div className="mx-auto max-w-4xl">
      <div className="space-y-4">
      {research.error && (
        <p className="rounded-md border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-sm text-amber-900 dark:text-amber-200">{research.error}</p>
      )}
      {research.notice && !ended && (
        <p className="rounded-md border border-violet-200 dark:border-violet-900 bg-violet-50 dark:bg-violet-950/40 px-3 py-2 text-sm text-violet-900 dark:text-violet-200">{research.notice}</p>
      )}
      {job && research.connection === 'reconnecting' && !ended && (
        <p className="rounded-md border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-sm text-amber-900 dark:text-amber-200">
          The connection to the agent's server broke off. Trying again… (if the server was stopped, start it with
          .\agent serve)
        </p>
      )}
      {job && !ended && <ResearchProgress job={job} events={research.events} />}
      {job && ended && (
        <>
          <ResearchResult job={job} onNew={research.reset} />
          <details className="group rounded-lg border border-slate-200 dark:border-slate-700">
            <summary className="cursor-pointer select-none px-4 py-2 text-sm text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100">
              What the agent did (progress log)
            </summary>
            <div className="p-2">
              <ResearchProgress job={job} events={research.events} />
            </div>
          </details>
          {/* The report itself, right here; a new key loads it afresh for a new research. */}
          {report && <ReportView key={report} name={report} scrollToTop={false} />}
        </>
      )}
      </div>
    </div>
  )
}
