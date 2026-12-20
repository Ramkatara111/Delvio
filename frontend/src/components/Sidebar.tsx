import { APP_NAME } from '../brand'
import Logo from './Logo'
import { useEffect, useRef, useState, type ReactNode } from 'react'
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
  onNewResearch?: () => void // "+ New research": back to the empty start
  collapsed?: boolean // folded to a thin strip (wider screens only)
  onToggleCollapsed?: () => void
  footer?: ReactNode // shown at the bottom: the theme button and the server status
  message?: string // shown instead of the list, e.g. while connecting
  mobileOpen?: boolean // phones: the sidebar slides in over the page (opened with the ☰ button)
  onMobileClose?: () => void
}

/**
 * The full-height sidebar on the left (9e, D-091): the title and a collapse button,
 * "+ New research", the saved research (pinned ones first under "Pinned", the rest
 * under "Recent", newest first), and at the bottom the theme button and server status.
 */
export default function Sidebar({
  topics, selected, onSelect, onDelete, onRename, onTogglePin,
  onNewResearch, collapsed = false, onToggleCollapsed, footer, message, mobileOpen = false, onMobileClose,
}: Props) {
  // Phones: when the sidebar slides in, the keyboard focus moves into it (its close button).
  const closeButton = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (mobileOpen) closeButton.current?.focus()
  }, [mobileOpen])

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
                onMobileClose?.()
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

  const collapseLabel = collapsed ? 'Expand the sidebar' : 'Collapse the sidebar'

  return (
    <aside
      id="sidebar"
      aria-label="Saved research"
      // Phones (below md): a panel fixed to the left edge that slides in and out; while it is
      // out of sight it is also invisible, so Tab can't reach its buttons. Only closing animates
      // the visibility (it turns hidden after the slide); opening makes it visible at once, so the
      // focus can move into it straight away. Wider screens: sticky, full height.
      className={`flex shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-40 max-md:w-72 max-md:max-w-[85vw] max-md:shadow-xl max-md:duration-200 md:h-full ${mobileOpen ? 'max-md:transition-[translate]' : 'max-md:invisible max-md:-translate-x-full max-md:transition-[translate,visibility]'} ${collapsed ? 'md:w-14' : 'md:w-72'}`}
    >
      {/* Top: the title and the collapse button */}
      <div className={`flex items-center gap-2 px-3 pt-3 ${collapsed ? 'md:justify-center md:px-2' : 'justify-between'}`}>
        <h1 className={`flex items-center gap-2 whitespace-nowrap text-lg font-semibold ${collapsed ? 'md:hidden' : ''}`}>
          <Logo />
          {APP_NAME}
        </h1>
        {onToggleCollapsed && (
          <button
            type="button"
            onClick={onToggleCollapsed}
            title={collapseLabel}
            aria-label={collapseLabel}
            aria-expanded={!collapsed}
            className="hidden rounded-md p-1.5 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 md:block"
          >
            <PanelIcon />
          </button>
        )}
        {onMobileClose && (
          <button
            ref={closeButton}
            type="button"
            onClick={onMobileClose}
            title="Close the sidebar"
            aria-label="Close the sidebar"
            className="rounded-md p-1.5 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 md:hidden"
          >
            <span aria-hidden="true" className="block h-5 w-5 text-center text-lg leading-5">✕</span>
          </button>
        )}
      </div>

      {/* "+ New research": back to the empty start */}
      {onNewResearch && (
        <div className={`px-3 pt-3 ${collapsed ? 'md:px-2' : ''}`}>
          <button
            type="button"
            onClick={() => {
              onMobileClose?.()
              onNewResearch()
            }}
            title="New research"
            aria-label={collapsed ? 'New research' : undefined}
            className={`flex w-full items-center gap-2 rounded-md border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800 ${collapsed ? 'md:justify-center md:px-0' : ''}`}
          >
            <span aria-hidden="true" className="text-base leading-none">+</span>
            <span className={collapsed ? 'md:hidden' : ''}>New research</span>
          </button>
        </div>
      )}

      {/* The saved research: a scrolling list between the top and the bottom */}
      <div className={`min-h-0 flex-1 overflow-y-auto px-3 pt-4 ${collapsed ? 'md:hidden' : ''}`}>
        {message ? (
          <p className="px-2 text-sm text-slate-500 dark:text-slate-400">{message}</p>
        ) : (
          <>
            {topics.length === 0 && <p className="px-2 text-sm text-slate-500 dark:text-slate-400">Nothing researched yet.</p>}
            <div>
              {sidebarGroups(topics).map((group) => (
                <section key={group.label} aria-label={group.label} className="mb-4">
                  <h2 className="mb-1 flex items-center gap-1 px-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    {group.pinned && <PinIcon />}
                    {group.label}
                  </h2>
                  <ul className="space-y-0.5">{group.topics.map(item)}</ul>
                </section>
              ))}
            </div>
          </>
        )}
      </div>

      {/* Bottom: the theme button, the server status and (9d) who is logged in */}
      {footer && (
        <div className={`flex flex-wrap items-center gap-3 border-t border-slate-200 px-3 py-3 dark:border-slate-800 ${collapsed ? 'md:flex-col md:px-2' : 'justify-between'}`}>
          {footer}
        </div>
      )}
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

/** An outline "side panel" icon for the collapse button: a window with a bar on the left. */
function PanelIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" data-icon="panel">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M9 4v16" />
    </svg>
  )
}
