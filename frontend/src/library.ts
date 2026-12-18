// Small helpers for showing saved research (pure logic, unit-tested).
import type { DeleteSummary, TopicSummary } from './api'

/** "2026-12-17 19:08", or "unknown time". */
export function formatWhen(when: string | null): string {
  return when ? when.replace('T', ' ') : 'unknown time'
}

/** A topic's reports, newest first, labelled: "Latest report", "Version 2 (older)", ... */
export function reportChoices(topic: Pick<TopicSummary, 'reports'>): { name: string; label: string }[] {
  const count = topic.reports.length
  return [...topic.reports].reverse().map((name, i) => ({
    name,
    label: i === 0 ? (count > 1 ? `Latest report (version ${count})` : 'Report') : `Version ${count - i} (older)`,
  }))
}

/** True if `report` was written from research `runName`: "<run>" or "<run>-2", "<run>-3"... */
export function reportBelongsTo(report: string, runName: string): boolean {
  const rest = report.slice(runName.length)
  return report.startsWith(runName) && (rest === '' || /^-\d+$/.test(rest))
}

/** After deleting research `runName`: should the open research and the open report close? */
export function closeAfterDelete(
  runName: string,
  openTopic: string | null,
  openReport: string | null,
): { closeTopic: boolean; closeReport: boolean } {
  return {
    closeTopic: openTopic === runName,
    closeReport: openReport !== null && reportBelongsTo(openReport, runName),
  }
}

/** "1 note", "2 notes". */
export function count(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? '' : 's'}`
}

/** One line saying what a delete removed, e.g. 'Deleted "Heat pumps": 44 notes, 30 passages, 6 saved pages and 2 reports.' */
export function deletedMessage(done: DeleteSummary): string {
  const kept = done.items_kept + done.pages_kept
  return (
    `Deleted "${done.topic}": ${count(done.notes_removed, 'note')}, ${count(done.passages_removed, 'passage')}, ` +
    `${count(done.pages_removed, 'saved page')} and ${count(done.reports.length, 'report')}.` +
    (kept ? ` Kept ${count(kept, 'item')} another research still uses.` : '')
  )
}

/** Moving through a menu's items with the arrow keys: wraps around; ±Infinity = first/last (Home, End). */
export function nextIndex(now: number, step: number, count: number): number {
  if (step === -Infinity) return 0
  if (step === Infinity) return count - 1
  if (now < 0) return step > 0 ? 0 : count - 1
  return (now + step + count) % count
}

/** Where a menu opens: under its button, right edges lined up, kept 8 px inside the window;
 *  above the button instead if there's no room below. */
export function menuPosition(
  button: { top: number; bottom: number; right: number },
  width: number,
  height: number,
  windowWidth: number,
  windowHeight: number,
): { left: number; top: number } {
  const left = Math.min(Math.max(button.right - width, 8), windowWidth - width - 8)
  const below = button.bottom + 4
  const top = below + height > windowHeight - 8 ? Math.max(button.top - height - 4, 8) : below
  return { left, top }
}
