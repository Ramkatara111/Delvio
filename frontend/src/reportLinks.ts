// Where a citation link in a report jumps to (see components/ReportMarkdown.tsx).

/** rehype-sanitize renames every id in a report to start with this (D-068). */
export const SAFE_ID_PREFIX = 'user-content-'

/** The element a same-page link like "#source-4" jumps to, or null for other links. */
export function jumpTarget(href: string | undefined): string | null {
  if (!href || !href.startsWith('#') || href.length < 2) return null
  return SAFE_ID_PREFIX + decodeURIComponent(href.slice(1))
}

