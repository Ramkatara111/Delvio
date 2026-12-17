import { useEffect, useState } from 'react'
import { getReport, type Report } from '../api'
import ReportMarkdown from './ReportMarkdown'

type Loaded = { state: 'loading' } | { state: 'ready'; report: Report } | { state: 'failed'; message: string }

/** One saved report, fetched from the server. */
interface Props {
  name: string
  onBack: () => void
  backLabel?: string
}

export default function ReportView({ name, onBack, backLabel = 'Back' }: Props) {
  const [loaded, setLoaded] = useState<Loaded>({ state: 'loading' })

  useEffect(() => {
    let ignore = false
    getReport(name).then(
      (report) => !ignore && setLoaded({ state: 'ready', report }),
      (error) => !ignore && setLoaded({ state: 'failed', message: error instanceof Error ? error.message : String(error) }),
    )
    window.scrollTo(0, 0)
    return () => {
      ignore = true
    }
  }, [name])

  return (
    <div>
      <button onClick={onBack} className="mb-4 text-sm text-blue-700 hover:underline">
        ← {backLabel}
      </button>
      {loaded.state === 'loading' && <p className="text-slate-500">Loading the report…</p>}
      {loaded.state === 'failed' && (
        <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{loaded.message}</p>
      )}
      {loaded.state === 'ready' && (
        <div className="rounded-lg border border-slate-200 bg-white p-6">
          <ReportMarkdown markdown={loaded.report.markdown} />
        </div>
      )}
    </div>
  )
}
