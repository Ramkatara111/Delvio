import type { MouseEvent, ReactNode } from 'react'
import Markdown from 'react-markdown'
import rehypeRaw from 'rehype-raw'
import rehypeSanitize from 'rehype-sanitize'
import { jumpTarget } from '../reportLinks'
import { HIGHLIGHT_CLASSES } from '../theme'

/*
 * A report is Markdown written by our agent, but it contains text from web pages (page
 * titles, facts), so it is treated as untrusted. Its source list uses a bit of HTML,
 * `<a id="source-4"></a>`, as the place a citation jumps to (D-038). So:
 *   rehype-raw      reads that HTML,
 *   rehype-sanitize then removes anything dangerous (scripts, onerror=..., javascript: links)
 *                   and renames every id to "user-content-..." so a page title can't clash
 *                   with the app's own element ids (the same rule GitHub uses).
 * Citations still point to "#source-4"; jumpTarget() finds "user-content-source-4".
 */
function ReportLink({ href, id, children }: { href?: string; id?: string; children?: ReactNode }) {
  // A jump target in the source list, <a id="source-4"></a> (no link): keep its id.
  if (!href) return <a id={id}>{children}</a>
  const target = jumpTarget(href)
  if (target) {
    // A citation: scroll to the source, and highlight it for a moment.
    const jump = (event: MouseEvent) => {
      event.preventDefault()
      const element = document.getElementById(target)
      const item = element?.closest('li') ?? element
      item?.scrollIntoView({ block: 'center' }) // instant: smooth scrolling can stall in a background tab
      item?.classList.add(...HIGHLIGHT_CLASSES)
      setTimeout(() => item?.classList.remove(...HIGHLIGHT_CLASSES), 1500)
    }
    return (
      <a href={href} onClick={jump} className="no-underline">
        {children}
      </a>
    )
  }
  // A web page: open it in a new tab, without giving that page access to ours.
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  )
}

/** A report's Markdown as a formatted, safe page. */
export default function ReportMarkdown({ markdown }: { markdown: string }) {
  return (
    <article className="prose prose-slate max-w-none dark:prose-invert prose-li:rounded prose-li:transition-colors">
      <Markdown rehypePlugins={[rehypeRaw, rehypeSanitize]} components={{ a: ReportLink }}>
        {markdown}
      </Markdown>
    </article>
  )
}
