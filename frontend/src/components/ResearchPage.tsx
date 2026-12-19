import type { ResearchJobState } from '../useResearchJob'
import ResearchProgress from './ResearchProgress'
import ResearchResult from './ResearchResult'

interface Props {
  research: ResearchJobState // owned by App, so the chat page can start research too
  onOpenReport?: (name: string) => void
}

/** A research after it was sent from the start screen's input box: its live progress, then the result. */
export default function ResearchPage({ research, onOpenReport }: Props) {
  const { job } = research
  const ended = job?.status === 'done' || job?.status === 'failed'

  return (
    <div className="space-y-4">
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
      {job && <ResearchProgress job={job} events={research.events} />}
      {job && ended && <ResearchResult job={job} onNew={research.reset} onOpenReport={onOpenReport} />}
    </div>
  )
}
