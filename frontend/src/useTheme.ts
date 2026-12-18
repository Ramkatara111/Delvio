import { useEffect, useState } from 'react'
import {
  applyTheme,
  initialTheme,
  otherTheme,
  readSavedTheme,
  saveTheme,
  SYSTEM_DARK_QUERY,
  type Theme,
} from './theme'

/** localStorage, or null where the browser refuses it. */
function browserStorage(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

/**
 * The page's theme and a function that switches it (Phase 9a, D-082).
 *
 * Until the user clicks, the page follows the computer's setting, also when it
 * changes while the page is open (e.g. Windows switching to dark at sunset).
 * After a click the choice is saved and the computer's setting is ignored.
 */
export function useTheme(): [Theme, () => void] {
  const [saved, setSaved] = useState<Theme | null>(() => readSavedTheme(browserStorage()))
  const [systemDark, setSystemDark] = useState(() => window.matchMedia(SYSTEM_DARK_QUERY).matches)
  const theme = initialTheme(saved, systemDark)

  useEffect(() => {
    applyTheme(document.documentElement, theme)
  }, [theme])

  useEffect(() => {
    if (saved) return                          // the user chose: ignore the computer from now on
    const system = window.matchMedia(SYSTEM_DARK_QUERY)
    const follow = () => setSystemDark(system.matches)
    system.addEventListener('change', follow)
    return () => system.removeEventListener('change', follow)
  }, [saved])

  function toggle() {
    const next = otherTheme(theme)
    saveTheme(browserStorage(), next)
    setSaved(next)
  }

  return [theme, toggle]
}
