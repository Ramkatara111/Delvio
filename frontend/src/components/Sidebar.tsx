import { useState } from 'react'
import type { TopicSummary } from '../api'
import { count, formatWhen } from '../library'

interface Props {
  topics: TopicSummary[]
  selected: string | null // the open topic's name
  onSelect: (name: string) => void
  onDelete?: (topic: TopicSummary) => void // opens the "Are you sure?" dialog
}

/** Every saved research, newest first; a click opens its details. */
export default function Sidebar({ topics, selected, onSelect, onDelete }: Props) {
  // On a phone the list is folded behind a button, so it doesn't push the page down (md: = wider screens).
  const [open, setOpen] = useState(false)
  return (
    <aside className="md:sticky md:top-4 md:max-h-[calc(100vh-2rem)] md:overflow-y-auto">
      <h2 className="hidden px-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400 md:block">
        Saved research ({topics.length})
      </h2>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="w-full rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 text-left text-sm font-medium md:hidden"
      >
        Saved research ({topics.length}) {open ? '▴' : '▾'}
      </button>
      {topics.length === 0 && <p className="mt-2 px-2 text-sm text-slate-500 dark:text-slate-400">Nothing researched yet.</p>}
      <ul className={`mt-2 space-y-0.5 ${open ? '' : 'hidden'} md:block`}>
        {topics.map((topic) => (
          <li key={topic.name} className="flex items-start gap-1">
            <button
              onClick={() => {
                setOpen(false)
                onSelect(topic.name)
              }}
              aria-current={topic.name === selected ? 'page' : undefined}
              className={`min-w-0 flex-1 rounded-md px-2 py-1.5 text-left ${topic.name === selected ? 'bg-blue-100 dark:bg-blue-900/40 text-blue-900 dark:text-blue-200' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}
            >
              <span className="line-clamp-2 text-sm font-medium">{topic.topic}</span>
              <span className="block text-xs text-slate-600 dark:text-slate-400">
                {formatWhen(topic.when).slice(0, 10)} · {count(topic.sources, 'source')}{topic.latest_report ? ' · report' : ''}
              </span>
            </button>
            {onDelete && (
              <button
                onClick={() => onDelete(topic)}
                title={`Delete “${topic.topic}”`}
                aria-label={`Delete research: ${topic.topic}`}
                className="mt-1 shrink-0 rounded-md p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-700 dark:text-slate-400 dark:hover:bg-red-950/40 dark:hover:text-red-300"
              >
                <TrashIcon />
              </button>
            )}
          </li>
        ))}
      </ul>
    </aside>
  )
}

/** An outline bin, drawn in the text colour like the theme icons. */
function TrashIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden data-icon="trash">
      <path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6" />
    </svg>
  )
}
