import { useEffect, useState } from 'react'
import { getTopic, type TopicDetails } from '../api'
import { website } from '../chat'
import { count, formatWhen, reportChoices } from '../library'

type Loaded = { state: 'loading' } | { state: 'ready'; topic: TopicDetails } | { state: 'failed'; message: string }

interface Props {
  name: string
  onOpenReport: (name: string) => void
}

/** One saved research: its sub-questions, sources and reports. */
export default function TopicView({ name, onOpenReport }: Props) {
  const [loaded, setLoaded] = useState<Loaded>({ state: 'loading' })

  useEffect(() => {
    let ignore = false
    getTopic(name).then(
      (topic) => !ignore && setLoaded({ state: 'ready', topic }),
      (error) => !ignore && setLoaded({ state: 'failed', message: error instanceof Error ? error.message : String(error) }),
    )
    return () => {
      ignore = true
    }
  }, [name])

  if (loaded.state === 'loading') return <p className="text-slate-500 dark:text-slate-400">Loading…</p>
  if (loaded.state === 'failed')
    return <p className="rounded-md border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 px-3 py-2 text-sm text-red-800 dark:text-red-300">{loaded.message}</p>

  const { topic } = loaded
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold">{topic.topic}</h2>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Researched {formatWhen(topic.when)} · {count(topic.sub_questions.length, 'sub-question')} · {count(topic.sources, 'source')}
        </p>
      </div>

      <section className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4">
        <h3 className="font-medium">Report</h3>
        {topic.reports.length === 0 ? (
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            No report yet. Write one from the command line: <code className="rounded bg-slate-100 dark:bg-slate-800 px-1">.\agent show {topic.number} --write</code>{' '}
            (about one Gemini call per sub-question, plus one).
          </p>
        ) : (
          <div className="mt-2 flex flex-wrap gap-2">
            {reportChoices(topic).map((report, i) => (
              <button
                key={report.name}
                onClick={() => onOpenReport(report.name)}
                className={
                  i === 0
                    ? 'rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700'
                    : 'rounded-md border border-slate-300 dark:border-slate-600 px-3 py-1.5 text-sm hover:bg-slate-50 dark:hover:bg-slate-800/50'
                }
              >
                {report.label}
              </button>
            ))}
          </div>
        )}
      </section>

      <section>
        <h3 className="font-medium">Sub-questions</h3>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
          {topic.sub_questions.map((sub, i) => (
            <li key={i}>
              {sub.question} <span className="text-slate-500 dark:text-slate-400">· {count(sub.sources, 'source')}</span>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h3 className="font-medium">Sources ({topic.source_list.length})</h3>
        <ol className="mt-2 space-y-1.5 text-sm">
          {topic.source_list.map((source) => (
            <li key={source.id} className="text-slate-700 dark:text-slate-300">
              [{source.id}]{' '}
              <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-blue-700 dark:text-blue-400 hover:underline">
                {source.title || source.url}
              </a>{' '}
              <span className="text-slate-500 dark:text-slate-400">
                — {website(source.url)} ({source.source_type === 'unknown' ? 'not rated' : `${source.source_type}, reliability ${source.reliability}`}
                {source.kind === 'pdf' ? ', PDF' : ''})
              </span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}
