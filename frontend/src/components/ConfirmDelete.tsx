import { useEffect, useRef, useState } from 'react'
import { deleteTopic, type DeleteSummary, type TopicSummary } from '../api'
import { count, formatWhen } from '../library'

interface Props {
  topic: TopicSummary
  onDeleted: (done: DeleteSummary) => void
  onClose: () => void
}

/**
 * "Are you sure?" before deleting a saved research (Phase 9b, D-084).
 *
 * Uses the browser's own <dialog> element: `showModal()` puts it on top, dims
 * the page behind it, keeps the keyboard inside it, and Esc closes it.
 * Nothing is deleted until the red button is clicked.
 */
export default function ConfirmDelete({ topic, onDeleted, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [state, setState] = useState<{ step: 'asking' | 'deleting' } | { step: 'failed'; message: string }>({
    step: 'asking',
  })

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  async function confirm() {
    setState({ step: 'deleting' })
    try {
      onDeleted(await deleteTopic(topic.name))
    } catch (error) {
      setState({ step: 'failed', message: error instanceof Error ? error.message : String(error) })
    }
  }

  return (
    <dialog
      ref={dialog}
      onCancel={onClose /* the Esc key */}
      aria-labelledby="delete-title"
      className="m-auto w-[min(28rem,calc(100%-2rem))] rounded-lg border border-slate-200 bg-white p-5 text-slate-800 shadow-xl backdrop:bg-black/50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
    >
      <h2 id="delete-title" className="text-lg font-semibold">
        Delete “{topic.topic}”?
      </h2>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        {formatWhen(topic.when)} · {count(topic.sources, 'source')} · {count(topic.reports.length, 'report')}
      </p>
      <p className="mt-3 text-sm">
        Its run, reports, saved pages and knowledge-base notes are removed, so Ask can no longer answer from it.
        Anything another research also uses is kept.
      </p>
      <p className="mt-3 font-medium text-red-800 dark:text-red-300">Are you sure? This cannot be undone.</p>

      {state.step === 'failed' && (
        <p className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          Not deleted: {state.message}
        </p>
      )}

      <div className="mt-5 flex justify-end gap-2">
        <button
          onClick={onClose}
          disabled={state.step === 'deleting'}
          autoFocus /* the safe choice has the focus: Enter alone never deletes */
          className="rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50 dark:border-slate-600 dark:hover:bg-slate-800/50"
        >
          Cancel
        </button>
        <button
          onClick={() => void confirm()}
          disabled={state.step === 'deleting'}
          className="rounded-md bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60"
        >
          {state.step === 'deleting' ? 'Deleting…' : 'Delete for good'}
        </button>
      </div>
    </dialog>
  )
}
