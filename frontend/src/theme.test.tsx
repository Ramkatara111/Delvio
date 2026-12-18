import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import ThemeSwitch from './components/ThemeSwitch'
import { applyTheme, resolveTheme, type ThemeRoot } from './theme'

describe('resolveTheme', () => {
  it('uses the chosen theme, whatever the computer says', () => {
    expect(resolveTheme('light', true)).toBe('light')
    expect(resolveTheme('dark', false)).toBe('dark')
  })
  it('follows the computer for Auto', () => {
    expect(resolveTheme('auto', true)).toBe('dark')
    expect(resolveTheme('auto', false)).toBe('light')
  })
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

describe('applyTheme', () => {
  it('adds the dark class and colour scheme for dark, and removes them for light', () => {
    const root = fakeRoot()
    applyTheme(root, 'dark')
    expect([...root.classes]).toEqual(['dark'])
    expect(root.style.colorScheme).toBe('dark')
    applyTheme(root, 'light')
    expect([...root.classes]).toEqual([])
    expect(root.style.colorScheme).toBe('light')
  })
})

describe('ThemeSwitch', () => {
  it('shows the three choices and marks the current one', () => {
    const html = renderToStaticMarkup(<ThemeSwitch choice="auto" onChange={() => {}} />)
    expect(html).toContain('Light')
    expect(html).toContain('Dark')
    expect(html).toMatch(/aria-pressed="true"[^>]*>Auto</)
    expect(html.match(/aria-pressed="true"/g)).toHaveLength(1)
  })
})
