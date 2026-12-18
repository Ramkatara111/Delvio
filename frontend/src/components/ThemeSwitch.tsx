import { toggleLabel, type Theme } from '../theme'

/**
 * The theme button in the header (Phase 9a, D-082): a sun in light mode and a
 * half-moon in dark mode; a click switches to the other theme. Plain outline
 * icons drawn in the text colour (`currentColor`): near-black in light mode,
 * light grey in dark mode, so the moon stays visible on the dark background.
 */
export default function ThemeSwitch({ theme, onToggle }: { theme: Theme; onToggle: () => void }) {
  const label = toggleLabel(theme)
  return (
    <button
      type="button"
      onClick={onToggle}
      title={label}
      aria-label={label}
      className="rounded-md p-1.5 text-slate-900 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
    >
      {theme === 'dark' ? <MoonIcon /> : <SunIcon />}
    </button>
  )
}

/** Shared settings for both outline icons: 20 px, no fill, lines in the text colour. */
const ICON = {
  width: 20,
  height: 20,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
}

function SunIcon() {
  return (
    <svg {...ICON} data-icon="sun">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg {...ICON} data-icon="moon">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  )
}
