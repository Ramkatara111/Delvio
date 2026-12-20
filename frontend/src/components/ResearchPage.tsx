import type { ComponentProps } from 'react'
import type { ResearchJobState } from '../useResearchJob'
import BottomComposer from './BottomComposer'
import type Composer from './Composer'
import ReportView from './ReportView'
import ResearchProgress from './ResearchProgress'
import ResearchResult from './ResearchResult'

interface Props {
  research: ResearchJobState // owned by App, so the chat page can start research too
  composer?: ComponentProps<typeof Composer> // the input box at the bottom (none in older tests)
}

/**
 * A research after it was sent from the input box (9e): its live progress while it
 * runs; once it has finished, a short result, the progress folded away, and the
 * report itself right below, in the main area.
 */
export default function ResearchPage({ research, composer }: Props) {
  const { job } = research
  const ended = job?.status === 'done' || job?.status === 'failed'
  const report = job?.status === 'done' ? job.result?.report_name : null

  return (
    // The page is at least as tall as the window, so the input box sits at the bottom even under a short result.
    <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-4xl flex-col">
      <div className="flex-1 space-y-4">
      {research.error && (
        <p className="rounded-md border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-sm text-amber-900 dark:text-amber-200">{research.error}</p>
      )}
      {research.notice && !ended && (
        <p className="rounded-md border border-blue-200 dark:border-blue-900 bg-blue-50 dark:bg-blue-950/40 px-3 py-2 text-sm text-blue-900 dark:text-blue-200">{research.notice}</p>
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
      {/* Like a chat app: the box to ask about it, or to research something new, stays at the bottom. */}
      {composer && <BottomComposer {...composer} />}
    </div>
  )
}
