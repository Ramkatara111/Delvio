import { useEffect, useState } from 'react'
import { getReport, type Report } from '../api'
import ReportMarkdown from './ReportMarkdown'

type Loaded = { state: 'loading' } | { state: 'ready'; report: Report } | { state: 'failed'; message: string }

/** One saved report, fetched from the server. */
interface Props {
  name: string
  onBack?: () => void // none: no Back link (the report shown under a finished research)
  backLabel?: string
  scrollToTop?: boolean // jump to the top when it opens (not when shown under the research)
}

export default function ReportView({ name, onBack, backLabel = 'Back', scrollToTop = true }: Props) {
  const [loaded, setLoaded] = useState<Loaded>({ state: 'loading' })

  useEffect(() => {
    let ignore = false
    getReport(name).then(
      (report) => !ignore && setLoaded({ state: 'ready', report }),
      (error) => !ignore && setLoaded({ state: 'failed', message: error instanceof Error ? error.message : String(error) }),
    )
    if (scrollToTop) (document.getElementById('page-scroll') ?? window).scrollTo(0, 0) // the page's scrolling area (C-042)
    return () => {
      ignore = true
    }
  }, [name, scrollToTop])

  return (
    <div>
      {onBack && (
        <button onClick={onBack} className="mb-4 text-sm text-blue-700 dark:text-blue-400 hover:underline">
          ← {backLabel}
        </button>
      )}
      {loaded.state === 'loading' && <p className="text-slate-500 dark:text-slate-400">Loading the report…</p>}
      {loaded.state === 'failed' && (
        <p className="rounded-md border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 px-3 py-2 text-sm text-red-800 dark:text-red-300">{loaded.message}</p>
      )}
      {loaded.state === 'ready' && (
        <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-6">
          <ReportMarkdown markdown={loaded.report.markdown} />
        </div>
      )}
    </div>
  )
}
