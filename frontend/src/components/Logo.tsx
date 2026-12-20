import { useId } from 'react'

/** The "d" of Delvio's logo (D-103), redrawn from frontend/public/delvio-logo.png in the
 *  original 1080 × 1080 coordinates: a stem with rounded left corners and a bowl that is the
 *  left half of an oval ring. The same path is in public/favicon.svg and public/icon.svg. */
export const LOGO_PATH =
  'M688 258H667A62 62 0 0 0 605 320V616A62 62 0 0 0 667 678H688Z M646 432A257 210 0 0 0 646 852V777A177 133 0 0 1 646 509Z'

/**
 * The logo on the page: only the purple "d", no square behind it, so it sits on the page's
 * own background. Its gradient comes from CSS (`--logo-from`, `--logo-to` in index.css):
 * the original lavender → violet in dark mode, a slightly darker purple in light mode so it
 * stays clearly visible on white.
 */
export default function Logo({ className = 'h-7 w-7' }: { className?: string }) {
  const gradient = `logo-${useId().replace(/:/g, '')}` // unique per logo on the page
  return (
    <svg viewBox="240 255 600 600" className={`shrink-0 ${className}`} aria-hidden="true">
      <defs>
        <linearGradient id={gradient} x1="393" y1="0" x2="688" y2="0" gradientUnits="userSpaceOnUse">
          <stop offset="0" style={{ stopColor: 'var(--logo-from)' }} />
          <stop offset="1" style={{ stopColor: 'var(--logo-to)' }} />
        </linearGradient>
      </defs>
      <path fill={`url(#${gradient})`} d={LOGO_PATH} />
    </svg>
  )
}
