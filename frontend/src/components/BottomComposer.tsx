import type { ComponentProps } from 'react'
import Composer from './Composer'

type Props = ComponentProps<typeof Composer>

/**
 * The input box stuck to the bottom of the window while the page above it scrolls,
 * like a chat app: under the chat, under a finished research and its report, and
 * under a saved research opened from the sidebar.
 */
export default function BottomComposer(props: Props) {
  return (
    <div className="sticky bottom-0 mx-auto mt-6 max-w-3xl bg-slate-50 pt-2 pb-4 dark:bg-slate-950">
      <Composer {...props} />
    </div>
  )
}
