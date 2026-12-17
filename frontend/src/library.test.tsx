import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { TopicSummary } from './api'
import Sidebar from './components/Sidebar'
import { formatWhen, reportChoices } from './library'

const topic = (name: string, extra: Partial<TopicSummary> = {}): TopicSummary => ({
  number: 1, name, topic: `Topic ${name}`, when: '2026-12-17T19:08', questions: 3, sources: 10,
  reports: [], latest_report: null, ...extra,
})

describe('reportChoices', () => {
  it('lists reports newest first, labelled', () => {
    expect(reportChoices({ reports: [] })).toEqual([])
    expect(reportChoices({ reports: ['x'] })).toEqual([{ name: 'x', label: 'Report' }])
    expect(reportChoices({ reports: ['x', 'x-2', 'x-3'] })).toEqual([
      { name: 'x-3', label: 'Latest report (version 3)' },
      { name: 'x-2', label: 'Version 2 (older)' },
      { name: 'x', label: 'Version 1 (older)' },
    ])
  })

  it('formats the time', () => {
    expect(formatWhen('2026-12-17T19:08')).toBe('2026-12-17 19:08')
    expect(formatWhen(null)).toBe('unknown time')
  })
})

describe('Sidebar', () => {
  it('lists the topics and marks the open one', () => {
    const out = renderToStaticMarkup(
      <Sidebar topics={[topic('a'), topic('b', { latest_report: 'b' })]} selected="b" onSelect={() => {}} />,
    )
    expect(out).toContain('Saved research (2)')
    expect(out).toContain('Topic a')
    expect(out).toContain('2026-12-17 · 10 sources · report')
    expect(out.match(/aria-current="page"/g)?.length).toBe(1)
  })

  it('says so when nothing is saved', () => {
    expect(renderToStaticMarkup(<Sidebar topics={[]} selected={null} onSelect={() => {}} />)).toContain('Nothing researched yet.')
  })
})
