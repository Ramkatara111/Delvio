import type { Job } from '../api'
import { useResearchJob } from '../useResearchJob'
import ResearchForm from './ResearchForm'
import ResearchProgress from './ResearchProgress'
import ResearchResult from './ResearchResult'

/** Enter a topic, start research, and watch it live. */
interface Props {
  onFinished?: (job: Job) => void
  onOpenReport?: (name: string) => void
}

export default function ResearchPage({ onFinished, onOpenReport }: Props) {
  const research = useResearchJob(onFinished)
  const { job } = research
  const busy = research.starting || job?.status === 'queued' || job?.status === 'running'
  const ended = job?.status === 'done' || job?.status === 'failed'

  return (
    <div className="space-y-4">
      {!ended && <ResearchForm disabled={busy} onStart={(...args) => void research.start(...args)} />}
      {research.error && (
        <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">{research.error}</p>
      )}
      {job && <ResearchProgress job={job} events={research.events} />}
      {job && ended && <ResearchResult job={job} onNew={research.reset} onOpenReport={onOpenReport} />}
    </div>
  )
}
