/**
 * Day/night theme (Phase 9a, D-081).
 *
 * The user picks Light, Dark or Auto. Auto follows the computer's own setting
 * (Windows: Settings → Personalisation → Colours), which the browser reports
 * through the CSS media query `prefers-color-scheme: dark`.
 *
 * How the page changes colour: Tailwind's `dark:` classes (e.g. `dark:bg-slate-900`)
 * apply only while the <html> element has the class `dark` (see index.css). So
 * switching the theme = adding or removing that one class.
 */

export type ThemeChoice = 'light' | 'dark' | 'auto'
export type Theme = 'light' | 'dark'

export const THEME_CHOICES: { value: ThemeChoice; label: string; title: string }[] = [
  { value: 'light', label: 'Light', title: 'Always light' },
  { value: 'dark', label: 'Dark', title: 'Always dark' },
  { value: 'auto', label: 'Auto', title: "Follow this computer's setting" },
]

/** The media query the browser answers with the computer's light/dark setting. */
export const SYSTEM_DARK_QUERY = '(prefers-color-scheme: dark)'

/** The theme to show: the user's choice, or for Auto the computer's setting. */
export function resolveTheme(choice: ThemeChoice, systemPrefersDark: boolean): Theme {
  if (choice === 'auto') return systemPrefersDark ? 'dark' : 'light'
  return choice
}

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
