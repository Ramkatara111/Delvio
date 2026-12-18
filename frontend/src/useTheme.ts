import { useEffect, useState } from 'react'
import { applyTheme, resolveTheme, SYSTEM_DARK_QUERY, type ThemeChoice } from './theme'

/**
 * The theme choice, applied to the page (Phase 9a, D-081).
 *
 * With Auto, the page also listens for the computer switching between light and
 * dark (for example at sunset with Windows' automatic setting) and follows at once.
 */
export function useTheme(): [ThemeChoice, (choice: ThemeChoice) => void] {
  // Light until every part of the page has dark styles (9a task 3 then makes Auto the default):
  // on a computer set to dark, Auto would open a half-dark page.
  const [choice, setChoice] = useState<ThemeChoice>('light')

  useEffect(() => {
    const system = window.matchMedia(SYSTEM_DARK_QUERY)
    const show = () => applyTheme(document.documentElement, resolveTheme(choice, system.matches))
    show()
    if (choice !== 'auto') return
    system.addEventListener('change', show)
    return () => system.removeEventListener('change', show)
  }, [choice])

  return [choice, setChoice]
}
