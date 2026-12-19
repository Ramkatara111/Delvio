import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { withShownName, type TopicSummary } from './api'
import ConfirmDelete from './components/ConfirmDelete'
import RenameBox from './components/RenameBox'
import Sidebar from './components/Sidebar'
import { cleanTitle, closeAfterDelete, deletedMessage, formatWhen, menuPosition, nextIndex, readSidebarCollapsed, reportBelongsTo, reportChoices, saveSidebarCollapsed, sidebarGroups, SIDEBAR_STORAGE_KEY, titleProblem } from './library'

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
    expect(out).toContain('Recent') // the group heading (the phone fold button is gone: 9e uses a ☰ panel)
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
  it('gives each research a labelled "⋯" menu with Rename, Pin and Delete, and no bin', () => {
    const html = renderToStaticMarkup(
      <Sidebar topics={[topic('a'), topic('b', { pinned: true })]} selected={null} onSelect={() => {}} onDelete={() => {}} />,
    )
    expect(html.match(/data-menu-button/g)).toHaveLength(2)
    expect(html).toContain('aria-label="Options for: Topic a"')
    expect(html).toContain('aria-haspopup="menu"')
    expect(html.match(/role="menu"/g)).toHaveLength(2)
    expect(html).toMatch(/popover="auto"/)
    expect(html).toContain('>Pin<')    // a, not pinned
    expect(html).toContain('>Unpin<')  // b, pinned
    expect(html.match(/>Delete</g)).toHaveLength(2)
    expect(html).not.toContain('trash')
    expect(renderToStaticMarkup(<Sidebar topics={[topic('a')]} selected={null} onSelect={() => {}} />)).not.toContain('data-menu-button')
  })
  it('greys out Rename and Pin until they are offered', () => {
    const without = renderToStaticMarkup(<Sidebar topics={[topic('a')]} selected={null} onSelect={() => {}} onDelete={() => {}} />)
    expect(without.match(/<button role="menuitem"[^>]*disabled=""/g)).toHaveLength(2)
    const withAll = renderToStaticMarkup(
      <Sidebar topics={[topic('a')]} selected={null} onSelect={() => {}} onDelete={() => {}} onRename={async () => {}} onTogglePin={async () => {}} />,
    )
    expect(withAll).not.toMatch(/<button role="menuitem"[^>]*disabled=""/)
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

describe('the "⋯" menu helpers', () => {
  it('moves with the arrow keys and wraps around', () => {
    expect(nextIndex(-1, 1, 3)).toBe(0)        // nothing focused yet: Down = first
    expect(nextIndex(-1, -1, 3)).toBe(2)       // Up = last
    expect(nextIndex(0, 1, 3)).toBe(1)
    expect(nextIndex(2, 1, 3)).toBe(0)         // past the end: back to the first
    expect(nextIndex(0, -1, 3)).toBe(2)
    expect(nextIndex(1, -Infinity, 3)).toBe(0) // Home
    expect(nextIndex(1, Infinity, 3)).toBe(2)  // End
  })
  it('opens under its button, inside the window, or above it if there is no room', () => {
    const button = { top: 100, bottom: 124, right: 300 }
    expect(menuPosition(button, 144, 110, 1200, 800)).toEqual({ left: 156, top: 128 })
    expect(menuPosition({ ...button, right: 100 }, 144, 110, 1200, 800).left).toBe(8)              // not off the left edge
    expect(menuPosition({ top: 740, bottom: 764, right: 300 }, 144, 110, 1200, 800).top).toBe(626) // no room below: above
  })
})

describe('renaming', () => {
  it('tidies a new name like the server does', () => {
    expect(cleanTitle('  Heat   pumps\n(for Ram) ')).toBe('Heat pumps (for Ram)')
  })
  it('refuses empty and too long names, accepts the rest', () => {
    expect(titleProblem('')).toBe("The name can't be empty.")
    expect(titleProblem('  \t ')).toBe("The name can't be empty.")
    expect(titleProblem('x'.repeat(121))).toMatch(/too long \(at most 120/)
    expect(titleProblem('x'.repeat(120))).toBeNull()
    expect(titleProblem('Café — notes')).toBeNull()
  })
  it('shows a labelled text box with the current name and the keys to use', () => {
    const html = renderToStaticMarkup(<RenameBox current="Topic a" onSave={async () => {}} onDone={() => {}} />)
    expect(html).toContain('aria-label="New name"')
    expect(html).toContain('value="Topic a"')
    expect(html).toContain('maxLength="120"')
    expect(html).toContain('Enter saves · Esc cancels')
  })
  it('shows the new name in the sidebar, keeping the original for the files', () => {
    const html = renderToStaticMarkup(
      <Sidebar topics={[topic('a', { title: 'My frogs' })]} selected={null} onSelect={() => {}} onDelete={() => {}} />,
    )
    expect(html).toContain('>My frogs<')
    expect(html).not.toContain('>Topic a<')
    expect(html).toContain('data-topic-button="a"')
  })
})

describe('an older server', () => {
  it('without shown names or pins still gives every research a name', () => {
    const old = { ...topic('a'), title: undefined, pinned: undefined } as unknown as TopicSummary
    expect(withShownName(old)).toMatchObject({ title: 'Topic a', pinned: false })
    expect(withShownName(topic('a', { title: 'Mine', pinned: true }))).toMatchObject({ title: 'Mine', pinned: true })
  })
})

describe('pinning', () => {
  it('puts pinned research in its own group first, keeping the order inside each group', () => {
    const list = [topic('c', { pinned: true }), topic('b'), topic('a', { pinned: true }), topic('z')]
    const groups = sidebarGroups(list)
    expect(groups.map((g) => g.label)).toEqual(['Pinned', 'Recent'])
    expect(groups[0].topics.map((t) => t.name)).toEqual(['c', 'a'])
    expect(groups[1].topics.map((t) => t.name)).toEqual(['b', 'z'])
  })
  it('shows only "Recent" when nothing is pinned, and no empty group', () => {
    expect(sidebarGroups([topic('a'), topic('b')])).toEqual([{ label: 'Recent', pinned: false, topics: [topic('a'), topic('b')] }])
    expect(sidebarGroups([topic('a', { pinned: true })]).map((g) => g.label)).toEqual(['Pinned'])
    expect(sidebarGroups([])).toEqual([])
  })
  it('shows the "Pinned" heading and a pin icon on pinned research only', () => {
    const html = renderToStaticMarkup(
      <Sidebar topics={[topic('p', { pinned: true }), topic('q')]} selected={null} onSelect={() => {}} onDelete={() => {}} />,
    )
    expect(html).toContain('aria-label="Pinned"')
    expect(html).toContain('Recent')
    expect(html.match(/data-icon="pin"/g)).toHaveLength(2) // the heading's and p's
    expect(html.indexOf('Topic p')).toBeLessThan(html.indexOf('Topic q'))
    const none = renderToStaticMarkup(<Sidebar topics={[topic('q')]} selected={null} onSelect={() => {}} onDelete={() => {}} />)
    expect(none).not.toContain('Pinned')
    expect(none).not.toContain('data-icon="pin"')
  })
})


describe('the full-height sidebar (9e)', () => {
  const render = (props: Partial<Parameters<typeof Sidebar>[0]> = {}) =>
    renderToStaticMarkup(<Sidebar topics={[topic('a')]} selected={null} onSelect={() => {}} {...props} />)

  it('has the title, a New research button and its footer', () => {
    const html = render({ onNewResearch: () => {}, footer: <span>FOOTER</span> })
    expect(html).toContain('AI Research Agent')
    expect(html).toContain('New research')
    expect(html).toContain('FOOTER')
  })
  it('labels the collapse button by what it will do', () => {
    expect(render({ onToggleCollapsed: () => {} })).toContain('aria-label="Collapse the sidebar"')
    expect(render({ onToggleCollapsed: () => {}, collapsed: true })).toContain('aria-label="Expand the sidebar"')
  })
  it('shows a message instead of the list while there is none', () => {
    const html = render({ message: 'Connecting…' })
    expect(html).toContain('Connecting…')
    expect(html).not.toContain('Topic a')
  })
  it('remembers whether it was folded, and starts open on a first visit', () => {
    const saved = new Map<string, string>()
    const storage = { getItem: (k: string) => saved.get(k) ?? null, setItem: (k: string, v: string) => void saved.set(k, v) }
    expect(readSidebarCollapsed(storage)).toBe(false)
    saveSidebarCollapsed(storage, true)
    expect(saved.get(SIDEBAR_STORAGE_KEY)).toBe('collapsed')
    expect(readSidebarCollapsed(storage)).toBe(true)
    const refusing = { getItem: () => { throw new Error('no storage') }, setItem: () => { throw new Error('no storage') } }
    expect(readSidebarCollapsed(refusing)).toBe(false)
    expect(() => saveSidebarCollapsed(refusing, true)).not.toThrow()
  })
})

describe('the sidebar on phones (9e)', () => {
  const render = (props: Partial<Parameters<typeof Sidebar>[0]> = {}) =>
    renderToStaticMarkup(<Sidebar topics={[topic('a')]} selected={null} onSelect={() => {}} onMobileClose={() => {}} {...props} />)

  it('is out of sight and out of the Tab order until the ☰ button opens it', () => {
    const closed = render()
    expect(closed).toContain('max-md:-translate-x-full')
    expect(closed).toContain('max-md:invisible')
    const open = render({ mobileOpen: true })
    expect(open).not.toContain('max-md:-translate-x-full')
    expect(open).not.toContain('max-md:invisible')
  })
  it('has a close button for phones and shows the whole list (no fold button)', () => {
    const html = render({ mobileOpen: true })
    expect(html).toContain('aria-label="Close the sidebar"')
    expect(html).toContain('id="sidebar"') // the ☰ button's aria-controls
    expect(html).toContain('Topic a')
    expect(html).not.toContain('Saved research (1)')
  })
})
