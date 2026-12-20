import { describe, expect, it } from 'vitest'
import { brightness, makeParticles, MAX_PARTICLES, MIN_PARTICLES, moveParticle, particleCount } from './starfield'

/** The same "random" numbers every time, so the tests are repeatable. */
function fixedRandom(): () => number {
  let seed = 42
  return () => (seed = (seed * 16807) % 2147483647) / 2147483647
}

describe('the starfield (D-102)', () => {
  it('keeps the number of particles small: fewer on phones, capped on big screens', () => {
    expect(particleCount(375, 812)).toBeGreaterThanOrEqual(MIN_PARTICLES)
    expect(particleCount(375, 812)).toBeLessThan(particleCount(1440, 900))
    expect(particleCount(3840, 2160)).toBe(MAX_PARTICLES)
    expect(particleCount(10, 10)).toBe(MIN_PARTICLES)
  })

  it('makes tiny, faint particles spread over the screen, a few of them glowing', () => {
    const particles = makeParticles(160, 1000, 800, fixedRandom())
    expect(particles).toHaveLength(160)
    for (const p of particles) {
      expect(p.x).toBeGreaterThanOrEqual(0)
      expect(p.x).toBeLessThan(1000)
      expect(p.r).toBeLessThanOrEqual(1.4)
      expect(brightness(p)).toBeLessThanOrEqual(0.85)
    }
    const glowing = particles.filter((p) => p.glow).length
    expect(glowing).toBeGreaterThan(0)
    expect(glowing).toBeLessThan(40)
  })

  it('drifts slowly and comes back at the other edge', () => {
    const [p] = makeParticles(1, 100, 100, fixedRandom())
    Object.assign(p, { x: 99, y: 1, vx: 5, vy: -5 })
    moveParticle(p, 1, 100, 100)
    expect(p.x).toBeCloseTo(4)
    expect(p.y).toBeCloseTo(96)
  })
})
