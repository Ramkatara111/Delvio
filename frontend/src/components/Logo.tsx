/** Delvio's mark: a white "D" on a blue rounded square, the same drawing as public/favicon.svg (D-101). */
export default function Logo({ className = 'h-7 w-7' }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={`shrink-0 ${className}`} aria-hidden="true">
      <rect width="48" height="48" rx="11" fill="#2563eb" />
      <path fill="#fff" fillRule="evenodd" d="M15 12h10a12 12 0 0 1 0 24H15zM21 18v12h4a6 6 0 0 0 0-12z" />
    </svg>
  )
}
