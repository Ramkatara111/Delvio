// Small helpers for showing saved research (pure logic, unit-tested).
import type { TopicSummary } from './api'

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
