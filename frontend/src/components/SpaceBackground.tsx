import { useEffect, useRef } from 'react'
import { brightness, FRAME_MS, makeParticles, moveParticle, particleCount, type Particle } from '../starfield'

const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'

/**
 * Dark mode's background (D-102): near-black, a very faint grid, one barely visible
 * prism glow, and slowly drifting particles on a canvas. It sits behind everything
 * (fixed, under the page), ignores the mouse and is hidden from screen readers.
 * The particles stop when the tab is hidden, and stand still for people who ask
 * their computer for reduced motion.
 */
export default function SpaceBackground() {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const element = canvas.current
    const context = element?.getContext('2d')
    if (!element || !context) return
    const still = window.matchMedia?.(REDUCED_MOTION)
    const halo = makeHalo()
    let particles: Particle[] = []
    let width = 0
    let height = 0
    let frame = 0
    let last = 0

    function resize() {
      width = window.innerWidth
      height = window.innerHeight
      const scale = Math.min(window.devicePixelRatio || 1, 2) // sharp on phones, not wasteful
      element!.width = Math.round(width * scale)
      element!.height = Math.round(height * scale)
      context!.setTransform(scale, 0, 0, scale, 0, 0)
      particles = makeParticles(particleCount(width, height), width, height)
      draw()
    }

    function draw() {
      context!.clearRect(0, 0, width, height)
      for (const p of particles) {
        const a = brightness(p)
        if (p.glow && halo) {
          const size = p.r * 14
          context!.globalAlpha = a * 0.5
          context!.drawImage(halo, p.x - size / 2, p.y - size / 2, size, size)
        }
        context!.globalAlpha = a
        context!.fillStyle = '#ffffff'
        context!.beginPath()
        context!.arc(p.x, p.y, p.r, 0, Math.PI * 2)
        context!.fill()
      }
      context!.globalAlpha = 1
    }

    function tick(now: number) {
      frame = requestAnimationFrame(tick)
      if (now - last < FRAME_MS) return
      const seconds = last ? Math.min((now - last) / 1000, 0.1) : 0
      last = now
      for (const p of particles) moveParticle(p, seconds, width, height)
      draw()
    }

    function start() {
      stop()
      if (document.hidden || still?.matches) return // a hidden tab or reduced motion: no animation
      last = 0
      frame = requestAnimationFrame(tick)
    }

    function stop() {
      cancelAnimationFrame(frame)
      frame = 0
    }

    resize()
    start()
    window.addEventListener('resize', resize)
    document.addEventListener('visibilitychange', start)
    still?.addEventListener?.('change', start)
    return () => {
      stop()
      window.removeEventListener('resize', resize)
      document.removeEventListener('visibilitychange', start)
      still?.removeEventListener?.('change', start)
    }
  }, [])

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#050505]" data-space-background>
      {/* A very faint grid, fading out towards the edges. */}
      <div className="space-grid absolute inset-0" />
      {/* One soft prism glow, barely visible. */}
      <div className="space-prism absolute -right-40 -top-40 h-[36rem] w-[36rem] rounded-full" />
      <canvas ref={canvas} className="absolute inset-0 h-full w-full" />
    </div>
  )
}

/** A small soft white dot, drawn once and reused for the glowing particles (cheaper than canvas shadows). */
function makeHalo(): HTMLCanvasElement | null {
  const halo = document.createElement('canvas')
  halo.width = halo.height = 32
  const context = halo.getContext('2d')
  if (!context) return null
  const gradient = context.createRadialGradient(16, 16, 0, 16, 16, 16)
  gradient.addColorStop(0, 'rgba(255,255,255,0.9)')
  gradient.addColorStop(0.3, 'rgba(200,215,255,0.35)')
  gradient.addColorStop(1, 'rgba(200,215,255,0)')
  context.fillStyle = gradient
  context.fillRect(0, 0, 32, 32)
  return halo
}
