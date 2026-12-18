import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import indexHtml from '../index.html?raw'
import ThemeSwitch from './components/ThemeSwitch'
import {
  applyTheme,
  initialTheme,
  otherTheme,
  readSavedTheme,
  saveTheme,
  THEME_STORAGE_KEY,
  toggleLabel,
  type ThemeRoot,
  type ThemeStorage,
} from './theme'

/** A stand-in for localStorage. */
function fakeStorage(start: Record<string, string> = {}): ThemeStorage & { data: Record<string, string> } {
  const data = { ...start }
  return { data, getItem: (key) => data[key] ?? null, setItem: (key, value) => { data[key] = value } }
}

const refusing: ThemeStorage = {
  getItem: () => { throw new Error('storage refused') },
  setItem: () => { throw new Error('storage refused') },
}

describe('the saved choice', () => {
  it('reads back what was saved', () => {
    const storage = fakeStorage()
    saveTheme(storage, 'dark')
    expect(storage.data[THEME_STORAGE_KEY]).toBe('dark')
    expect(readSavedTheme(storage)).toBe('dark')
  })
  it('is null on a first visit, for unknown values, and when the browser refuses storage', () => {
    expect(readSavedTheme(fakeStorage())).toBeNull()
    expect(readSavedTheme(fakeStorage({ [THEME_STORAGE_KEY]: 'auto' }))).toBeNull()
    expect(readSavedTheme(refusing)).toBeNull()
    expect(readSavedTheme(null)).toBeNull()
    expect(() => saveTheme(refusing, 'dark')).not.toThrow()
  })
})

describe('initialTheme', () => {
  it("starts with the computer's setting on a first visit", () => {
    expect(initialTheme(null, true)).toBe('dark')
    expect(initialTheme(null, false)).toBe('light')
  })
  it("uses the saved choice, whatever the computer's setting", () => {
    expect(initialTheme('light', true)).toBe('light')
    expect(initialTheme('dark', false)).toBe('dark')
  })
})

it('a click switches to the other theme, and the label says so', () => {
  expect(otherTheme('light')).toBe('dark')
  expect(otherTheme('dark')).toBe('light')
  expect(toggleLabel('light')).toBe('Switch to dark mode')
  expect(toggleLabel('dark')).toBe('Switch to light mode')
})

/** A stand-in for <html>: records its classes and colour scheme. */
function fakeRoot(): ThemeRoot & { classes: Set<string> } {
  const classes = new Set<string>()
  return {
    classes,
    classList: { toggle: (name: string, on: boolean) => (on ? classes.add(name) : classes.delete(name)) },
    style: { colorScheme: '' },
  }
}

it('applyTheme adds the dark class and colour scheme for dark, and removes them for light', () => {
  const root = fakeRoot()
  applyTheme(root, 'dark')
  expect([...root.classes]).toEqual(['dark'])
  expect(root.style.colorScheme).toBe('dark')
  applyTheme(root, 'light')
  expect([...root.classes]).toEqual([])
  expect(root.style.colorScheme).toBe('light')
})

describe('ThemeSwitch', () => {
  it('shows a sun in light mode, labelled to switch to dark', () => {
    const html = renderToStaticMarkup(<ThemeSwitch theme="light" onToggle={() => {}} />)
    expect(html).toContain('data-icon="sun"')
    expect(html).not.toContain('data-icon="moon"')
    expect(html).toContain('aria-label="Switch to dark mode"')
    expect(html).toContain('title="Switch to dark mode"')
  })
  it('shows a half-moon in dark mode, labelled to switch to light', () => {
    const html = renderToStaticMarkup(<ThemeSwitch theme="dark" onToggle={() => {}} />)
    expect(html).toContain('data-icon="moon"')
    expect(html).toContain('aria-label="Switch to light mode"')
  })
  it('draws plain outline icons in the text colour, never yellow', () => {
    for (const theme of ['light', 'dark'] as const) {
      const html = renderToStaticMarkup(<ThemeSwitch theme={theme} onToggle={() => {}} />)
      expect(html).toContain('fill="none"')
      expect(html).toContain('stroke="currentColor"')
      expect(html).toContain('text-slate-900')        // near-black in light mode
      expect(html).toContain('dark:text-slate-200')   // light grey in dark mode
      expect(html).not.toMatch(/yellow|amber/)
    }
  })
})

it('index.html applies the theme before the page draws, with the same key', () => {
  expect(indexHtml).toContain(`localStorage.getItem('${THEME_STORAGE_KEY}')`)
  expect(indexHtml).toContain('prefers-color-scheme: dark')
})
