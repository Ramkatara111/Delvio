import { useState } from 'react'
import type { TopicSummary } from '../api'
import { count, formatWhen, sidebarGroups } from '../library'
import RenameBox from './RenameBox'
import ResearchMenu from './ResearchMenu'

interface Props {
  topics: TopicSummary[]
  selected: string | null // the open topic's name
  onSelect: (name: string) => void
  onDelete?: (topic: TopicSummary) => void // opens the "Are you sure?" dialog
  onRename?: (topic: TopicSummary, title: string) => Promise<void> // saves the new name on the server
  onTogglePin?: (topic: TopicSummary) => Promise<void> // pins or unpins it on the server
}

/** Every saved research: pinned ones first under "Pinned", then the rest, newest first. A click opens one. */
export default function Sidebar({ topics, selected, onSelect, onDelete, onRename, onTogglePin }: Props) {
  // On a phone the list is folded behind a button, so it doesn't push the page down (md: = wider screens).
  const [open, setOpen] = useState(false)
  // The research being renamed: its name turns into a text box (D-085).
  const [renaming, setRenaming] = useState<string | null>(null)

  /** After renaming: back to the list, with the keyboard focus on that research again. */
  function renamed(name: string) {
    setRenaming(null)
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-topic-button="${CSS.escape(name)}"]`)?.focus())
  }

  /** Pin or unpin; the item moves to the other group, so the focus is put back on it. */
  async function togglePin(topic: TopicSummary) {
    await onTogglePin?.(topic)
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-topic-button="${CSS.escape(topic.name)}"]`)?.focus())
  }

  /** One saved research: its name (or the rename box) and its "⋯" menu. */
  function item(topic: TopicSummary) {
    return (
      <li key={topic.name} className="group flex items-start gap-1">
        {renaming === topic.name && onRename ? (
          <RenameBox
            current={topic.title}
            onSave={(title) => onRename(topic, title)}
            onDone={() => renamed(topic.name)}
          />
        ) : (
          <>
            <button
              data-topic-button={topic.name}
              onClick={() => {
                setOpen(false)
                onSelect(topic.name)
              }}
              aria-current={topic.name === selected ? 'page' : undefined}
              className={`min-w-0 flex-1 rounded-md px-2 py-1.5 text-left ${topic.name === selected ? 'bg-blue-100 dark:bg-blue-900/40 text-blue-900 dark:text-blue-200' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}
            >
              <span className="line-clamp-2 text-sm font-medium">
                {topic.pinned && <PinIcon className="mr-1 inline-block align-[-2px]" />}
                {topic.title}
              </span>
              <span className="block text-xs text-slate-600 dark:text-slate-400">
                {formatWhen(topic.when).slice(0, 10)} · {count(topic.sources, 'source')}{topic.latest_report ? ' · report' : ''}
              </span>
            </button>
            {onDelete && (
              <ResearchMenu
                topic={topic}
                onDelete={() => onDelete(topic)}
                onRename={onRename && (() => setRenaming(topic.name))}
                onTogglePin={onTogglePin && (() => void togglePin(topic))}
              />
            )}
          </>
        )}
      </li>
    )
  }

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
      <div className={`mt-2 ${open ? '' : 'hidden'} md:block`}>
        {sidebarGroups(topics).map((group) => (
          <section key={group.label ?? 'all'} aria-label={group.label ?? undefined} className="mb-3">
            {group.label && (
              <h3 className="mb-1 flex items-center gap-1 px-2 text-xs font-medium text-slate-500 dark:text-slate-400">
                {group.pinned && <PinIcon />}
                {group.label}
              </h3>
            )}
            <ul className="space-y-0.5">{group.topics.map(item)}</ul>
          </section>
        ))}
      </div>
    </aside>
  )
}

/** An outline pushpin, drawn in the text colour like the other icons. */
function PinIcon({ className = '' }: { className?: string }) {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" strokeLinejoin="round" aria-label="pinned" role="img" data-icon="pin" className={className}>
      <path d="M12 17v5M9 3h6l-1 6 4 4v2H6v-2l4-4-1-6z" />
    </svg>
  )
}
