import { useEffect, useState } from 'react'

/** The time in seconds (like Date.now() / 1000), updated every second: for countdowns. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => clearInterval(timer) // stop ticking when the countdown leaves the page
  }, [])
  return now
}
