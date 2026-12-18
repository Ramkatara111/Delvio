/**
 * Day/night theme (Phase 9a, D-081, D-082).
 *
 * One sun/moon button switches between light and dark. On a first visit the page
 * starts with the computer's own setting (Windows: Settings → Personalisation →
 * Colours), which the browser reports through the CSS media query
 * `prefers-color-scheme: dark`. After a click the choice is saved in the browser
 * (localStorage) and used on every later visit.
 *
 * How the page changes colour: Tailwind's `dark:` classes (e.g. `dark:bg-slate-900`)
 * apply only while the <html> element has the class `dark` (see index.css). So
 * switching the theme = adding or removing that one class.
 */

export type Theme = 'light' | 'dark'

/** Where the choice is saved in the browser. index.html reads the same key
 * before the page draws (no flash of the wrong theme): keep the two in step. */
export const THEME_STORAGE_KEY = 'research-agent-theme'

/** The media query the browser answers with the computer's light/dark setting. */
export const SYSTEM_DARK_QUERY = '(prefers-color-scheme: dark)'

/** The part of localStorage we use (an interface, so tests can pass a stand-in). */
export interface ThemeStorage {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

/** The saved choice, or null if there is none (a first visit) or it is unreadable. */
export function readSavedTheme(storage: ThemeStorage | null): Theme | null {
  try {
    const value = storage?.getItem(THEME_STORAGE_KEY)
    return value === 'light' || value === 'dark' ? value : null
  } catch {
    return null           // the browser may refuse storage (e.g. strict privacy settings)
  }
}

/** Save the choice. If the browser refuses, the theme still works until reload. */
export function saveTheme(storage: ThemeStorage | null, theme: Theme): void {
  try {
    storage?.setItem(THEME_STORAGE_KEY, theme)
  } catch {
    // nothing to do: the choice just isn't remembered
  }
}

/** The theme to show: the saved choice, otherwise the computer's setting. */
export function initialTheme(saved: Theme | null, systemPrefersDark: boolean): Theme {
  return saved ?? (systemPrefersDark ? 'dark' : 'light')
}

export function otherTheme(theme: Theme): Theme {
  return theme === 'dark' ? 'light' : 'dark'
}

/** What the button does, for its tooltip and for screen readers. */
export function toggleLabel(theme: Theme): string {
  return theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
}

/** The short yellow highlight on a source after clicking its [n]: a pale yellow on the
 * light page, a dim yellow on the dark one (pale yellow behind light text is unreadable).
 * Added from code (classList), so both classes are listed here for Tailwind to find. */
export const HIGHLIGHT_CLASSES = ['bg-yellow-100', 'dark:bg-yellow-400/20']

/** The part of the <html> element we change (an interface, so tests can pass a stand-in). */
export interface ThemeRoot {
  classList: { toggle(name: string, on: boolean): unknown }
  style: { colorScheme: string }
}

/** Show `theme` on the page: the `dark` class for Tailwind, and `color-scheme`
 * so the browser's own parts (scrollbars, form controls) match. */
export function applyTheme(root: ThemeRoot, theme: Theme): void {
  root.classList.toggle('dark', theme === 'dark')
  root.style.colorScheme = theme
}
