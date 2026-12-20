import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { TITLE_MAX_CHARS } from '../api'
import { cleanTitle, titleProblem } from '../library'

interface Props {
  current: string // the name shown now
  onSave: (title: string) => Promise<void> // saves on the server; throws if it can't
  onDone: () => void // close the box (after saving, or cancelled)
}

/**
 * Renaming a saved research in place (D-085): the name becomes a text box.
 * Enter saves, Escape cancels; clicking elsewhere saves too, if the name is usable.
 * Empty names are refused here and on the server.
 */
export default function RenameBox({ current, onSave, onDone }: Props) {
  const [value, setValue] = useState(current)
  const [problem, setProblem] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const finished = useRef(false) // Escape, Enter and leaving the box must only act once

  useEffect(() => {
    input.current?.focus()
    input.current?.select() // typing replaces the old name at once
  }, [])

  function close() {
    finished.current = true
    onDone()
  }

  async function save() {
    const title = cleanTitle(value)
    if (title === current) return close() // nothing changed
    finished.current = true
    setSaving(true)
    try {
      await onSave(title)
      onDone()
    } catch (error) {
      // e.g. the server is off or refuses: keep the box open with the reason.
      finished.current = false
      setSaving(false)
      setProblem(`Not renamed: ${error instanceof Error ? error.message : String(error)}`)
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (saving) return // wait for the server's answer
    if (event.key === 'Escape') {
      event.preventDefault()
      close()
    } else if (event.key === 'Enter') {
      event.preventDefault()
      const reason = titleProblem(value)
      if (reason) setProblem(reason)
      else void save()
    }
  }

  /** Clicking or tabbing away: save a usable new name, otherwise just close. */
  function onBlur() {
    if (finished.current || saving) return
    if (titleProblem(value)) close()
    else void save()
  }

  return (
    <div className="min-w-0 flex-1 px-1 py-1">
      <input
        ref={input}
        value={value}
        maxLength={TITLE_MAX_CHARS}
        // Read-only (not disabled) while saving: a disabled box loses the keyboard focus,
        // and after a failed save Escape and Enter must still reach it.
        readOnly={saving}
        aria-busy={saving || undefined}
        aria-label="New name"
        aria-invalid={problem ? true : undefined}
        aria-describedby={problem ? 'rename-problem' : undefined}
        onChange={(event) => {
          setValue(event.target.value)
          setProblem(null)
        }}
        onKeyDown={onKeyDown}
        onBlur={onBlur}
        className="w-full rounded border border-violet-500 bg-white px-1.5 py-1 text-sm font-medium text-slate-900 outline-none focus:ring-2 focus:ring-violet-500/40 read-only:opacity-60 dark:bg-[#0c0d11] dark:text-slate-100"
      />
      {problem ? (
        <p id="rename-problem" role="alert" className="mt-1 text-xs text-red-700 dark:text-red-300">
          {problem}
        </p>
      ) : (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Enter saves · Esc cancels</p>
      )}
    </div>
  )
}
