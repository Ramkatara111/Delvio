import { THEME_CHOICES, type ThemeChoice } from '../theme'

/** The Light / Dark / Auto switch in the header (Phase 9a). */
export default function ThemeSwitch({ choice, onChange }: { choice: ThemeChoice; onChange: (choice: ThemeChoice) => void }) {
  return (
    <div role="group" aria-label="Theme" className="flex rounded-md border border-slate-200 p-0.5 text-xs dark:border-slate-700">
      {THEME_CHOICES.map(({ value, label, title }) => (
        <button
          key={value}
          type="button"
          title={title}
          aria-pressed={choice === value}
          onClick={() => onChange(value)}
          className={`rounded px-2 py-1 ${
            choice === value
              ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900'
              : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}
