import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { TopicSummary } from './api'
import ConfirmDelete from './components/ConfirmDelete'
import Sidebar from './components/Sidebar'
import { closeAfterDelete, deletedMessage, formatWhen, reportBelongsTo, reportChoices } from './library'

const topic = (name: string, extra: Partial<TopicSummary> = {}): TopicSummary => ({
  number: 1, name, topic: `Topic ${name}`, title: `Topic ${name}`, pinned: false, when: '2026-12-17T19:08', questions: 3, sources: 10,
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

describe('after deleting a research', () => {
  const run = '20261218-100000_heat-pumps'
  it('knows which reports belong to it', () => {
    expect(reportBelongsTo(run, run)).toBe(true)
    expect(reportBelongsTo(`${run}-2`, run)).toBe(true)
    expect(reportBelongsTo(`${run}-pros`, run)).toBe(false)              // another research's name
    expect(reportBelongsTo('20261218-100000_heat', run)).toBe(false)
  })
  it('closes the open research and report only if they were the deleted one', () => {
    expect(closeAfterDelete(run, run, `${run}-2`)).toEqual({ closeTopic: true, closeReport: true })
    expect(closeAfterDelete(run, 'other', 'other-2')).toEqual({ closeTopic: false, closeReport: false })
    expect(closeAfterDelete(run, null, null)).toEqual({ closeTopic: false, closeReport: false })
  })
  it('says what was removed and kept', () => {
    const done = { name: run, topic: 'Heat pumps', reports: [`${run}.md`, `${run}-2.md`], notes_removed: 44,
      passages_removed: 30, items_kept: 0, pages_removed: 6, pages_kept: 0 }
    expect(deletedMessage(done)).toBe('Deleted "Heat pumps": 44 notes, 30 passages, 6 saved pages and 2 reports.')
    expect(deletedMessage({ ...done, reports: [`${run}.md`], items_kept: 3, pages_kept: 1 })).toBe(
      'Deleted "Heat pumps": 44 notes, 30 passages, 6 saved pages and 1 report. Kept 4 items another research still uses.')
    expect(deletedMessage({ ...done, notes_removed: 1, passages_removed: 1, pages_removed: 1, reports: [], items_kept: 1 }))
      .toBe('Deleted "Heat pumps": 1 note, 1 passage, 1 saved page and 0 reports. Kept 1 item another research still uses.')
  })
})

describe('deleting from the sidebar', () => {
  it('shows a labelled trash button on each research, only when deleting is offered', () => {
    const html = renderToStaticMarkup(
      <Sidebar topics={[topic('a'), topic('b')]} selected={null} onSelect={() => {}} onDelete={() => {}} />,
    )
    expect(html.match(/data-icon="trash"/g)).toHaveLength(2)
    expect(html).toContain('aria-label="Delete research: Topic a"')
    expect(renderToStaticMarkup(<Sidebar topics={[topic('a')]} selected={null} onSelect={() => {}} />)).not.toContain('trash')
  })
  it('asks "Are you sure? This cannot be undone." with Cancel focused first', () => {
    const html = renderToStaticMarkup(
      <ConfirmDelete topic={topic('a', { reports: ['a', 'a-2'] })} onDeleted={() => {}} onClose={() => {}} />,
    )
    expect(html).toContain('Delete “Topic a”?')
    expect(html).toContain('Are you sure? This cannot be undone.')
    expect(html).toContain('2 reports')
    expect(html).toMatch(/<button[^>]*autofocus[^>]*>Cancel<\/button>/i)
    expect(html).toContain('Delete for good')
  })
})
