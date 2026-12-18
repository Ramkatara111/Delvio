import type { WaitInfo } from '../api'
import { waitText } from '../progress'
import { useNow } from '../useNow'

/** A live line while the agent waits for a busy Gemini, counting down to the next try (9c). */
export default function WaitNotice({ wait }: { wait: WaitInfo }) {
  const now = useNow()
  return (
    <p
      role="status"
      className="rounded-md border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-sm text-amber-900 dark:text-amber-200"
    >
      {waitText(wait, now)}
    </p>
  )
}
