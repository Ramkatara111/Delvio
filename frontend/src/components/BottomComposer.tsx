import type { ComponentProps } from 'react'
import Composer from './Composer'

type Props = ComponentProps<typeof Composer>

/**
 * The input box in its own strip at the bottom of the window, below the page's scrolling
 * area (D-100, C-042): the page scrolls above it and ends at its top edge, so the box
 * never covers the research, a report or the chat.
 */
export default function BottomComposer(props: Props) {
  return (
    <div className="shrink-0 bg-slate-50 px-6 pt-2 pb-4 dark:bg-transparent" data-bottom-composer>
      <div className="mx-auto max-w-3xl">
        <Composer {...props} />
      </div>
    </div>
  )
}
