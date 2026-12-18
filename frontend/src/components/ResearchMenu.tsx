import { useId, useRef, type KeyboardEvent } from 'react'
import type { TopicSummary } from '../api'
import { menuPosition, nextIndex } from '../library'

interface Props {
  topic: TopicSummary
  onDelete: () => void
  onRename?: () => void // not given yet = the item is shown greyed out
  onTogglePin?: () => void
}

/**
 * The "⋯" menu of one saved research: Rename, Pin/Unpin, Delete (D-085).
 *
 * The menu is a browser *popover*: it draws on top of everything (the scrolling
 * sidebar can't cut it off), and the browser closes it on Escape or a click
 * elsewhere and gives the keyboard focus back to the "⋯" button.
 */
export default function ResearchMenu({ topic, onDelete, onRename, onTogglePin }: Props) {
  const id = useId()
  const button = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)

  /** When it opens: place it under the "⋯" button, focus the first item, close on scroll. */
  function opened(event: { newState: string }) {
    const element = menu.current
    if (event.newState !== 'open' || !element || !button.current) return
    const place = menuPosition(button.current.getBoundingClientRect(), element.offsetWidth, element.offsetHeight, window.innerWidth, window.innerHeight)
    element.style.left = `${place.left}px`
    element.style.top = `${place.top}px`
    element.querySelector<HTMLButtonElement>('[role="menuitem"]:not([disabled])')?.focus()
    // The menu is fixed on the screen: if the page scrolls, close it rather than leave it floating.
    const close = () => element.hidePopover()
    window.addEventListener('scroll', close, { capture: true, once: true })
    window.addEventListener('resize', close, { once: true })
  }

  /** Arrow keys move between the items (Escape is handled by the browser). */
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const items = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not([disabled])')]
    const step = { ArrowDown: 1, ArrowUp: -1, Home: -Infinity, End: Infinity }[event.key]
    if (step === undefined || items.length === 0) return
    event.preventDefault()
    const now = items.indexOf(document.activeElement as HTMLButtonElement)
    items[nextIndex(now, step, items.length)].focus()
  }

  /** Close the menu, then do what the item says. */
  function choose(action?: () => void) {
    menu.current?.hidePopover()
    action?.()
  }

  const itemClass =
    'flex w-full items-center gap-2 rounded px-3 py-1.5 text-left hover:bg-slate-100 focus:bg-slate-100 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50 dark:hover:bg-slate-800 dark:focus:bg-slate-800'
  return (
    <>
      <button
        ref={button}
        popoverTarget={id}
        aria-haspopup="menu"
        aria-label={`Options for: ${topic.title}`}
        title="Options"
        data-menu-button
        // Hidden until the mouse is over the item, on screens with a mouse; always shown on phones
        // (no hover there) and whenever the keyboard focus is on it.
        className="mt-1 shrink-0 rounded-md px-1.5 py-0.5 text-lg leading-none text-slate-500 hover:bg-slate-200 hover:text-slate-900 focus-visible:opacity-100 group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:hover)]:opacity-0 dark:text-slate-400 dark:hover:bg-slate-700 dark:hover:text-slate-100"
      >
        ⋯
      </button>
      <div
        ref={menu}
        id={id}
        popover="auto"
        role="menu"
        aria-label={`Options for: ${topic.title}`}
        onToggle={opened}
        onKeyDown={onKeyDown}
        className="fixed inset-auto m-0 w-36 rounded-md border border-slate-200 bg-white p-1 text-sm text-slate-800 shadow-lg dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
      >
        <button role="menuitem" className={itemClass} disabled={!onRename} onClick={() => choose(onRename)}>
          Rename
        </button>
        <button role="menuitem" className={itemClass} disabled={!onTogglePin} onClick={() => choose(onTogglePin)}>
          {topic.pinned ? 'Unpin' : 'Pin'}
        </button>
        <button
          role="menuitem"
          className={`${itemClass} text-red-700 dark:text-red-300`}
          onClick={() => choose(onDelete)}
        >
          Delete
        </button>
      </div>
    </>
  )
}
