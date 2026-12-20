/**
 * The drifting particles behind the page in dark mode (D-102): plain numbers here,
 * drawn by components/SpaceBackground.tsx. Kept apart from the drawing so it can be tested.
 */

export interface Particle {
  x: number // position in CSS pixels
  y: number
  r: number // radius in CSS pixels (tiny: 0.3–1.4)
  vx: number // speed in pixels per second (slow drift)
  vy: number
  alpha: number // base brightness 0–1
  twinkle: number // phase of the slow brightness wave
  glow: boolean // a few particles get a soft halo
}

/** Roughly one particle per 9,000 square pixels, 40 at least, 160 at most (phones get fewer). */
export const PARTICLES_PER_AREA = 9000
export const MIN_PARTICLES = 40
export const MAX_PARTICLES = 160
/** Drawing at about 30 frames a second is smooth enough for slow dust and saves battery. */
export const FRAME_MS = 1000 / 30

export function particleCount(width: number, height: number): number {
  const wanted = Math.round((width * height) / PARTICLES_PER_AREA)
  return Math.max(MIN_PARTICLES, Math.min(MAX_PARTICLES, wanted))
}

/** New particles spread over the whole area. `random` is Math.random in the page, fixed in tests. */
export function makeParticles(count: number, width: number, height: number, random: () => number = Math.random): Particle[] {
  return Array.from({ length: count }, () => {
    const angle = random() * Math.PI * 2
    const speed = 2 + random() * 6 // 2–8 px per second: you notice it only if you look
    return {
      x: random() * width,
      y: random() * height,
      r: 0.3 + random() * 1.1,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 1.5, // a slight upward drift overall, like dust in light
      alpha: 0.25 + random() * 0.5,
      twinkle: random() * Math.PI * 2,
      glow: random() < 0.12,
    }
  })
}

/** Move a particle by `seconds`; one leaving an edge comes back at the opposite edge. */
export function moveParticle(p: Particle, seconds: number, width: number, height: number): void {
  p.x = wrap(p.x + p.vx * seconds, width)
  p.y = wrap(p.y + p.vy * seconds, height)
  p.twinkle += seconds * 0.8
}

/** Brightness right now: the base, gently rising and falling (never above 0.85). */
export function brightness(p: Particle): number {
  return Math.min(0.85, p.alpha * (0.75 + 0.25 * Math.sin(p.twinkle)))
}

function wrap(value: number, size: number): number {
  if (size <= 0) return 0
  return ((value % size) + size) % size
}
