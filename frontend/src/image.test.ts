import { renderToStaticMarkup } from 'react-dom/server'
import { createElement } from 'react'
import { describe, expect, it } from 'vitest'
import { fileSize, IMAGE_ACCEPT, IMAGE_MAX_BYTES, imageProblem } from './image'
import ImageReplyView from './components/ImageReplyView'
import type { ImageReply } from './api'

describe('photos for image questions (9f)', () => {
  it('allows JPG, PNG and WebP up to 5 MB, like the server', () => {
    expect(IMAGE_ACCEPT).toBe('image/jpeg,image/png,image/webp')
    expect(imageProblem({ type: 'image/png', size: 1000 })).toBeNull()
    expect(imageProblem({ type: 'image/webp', size: IMAGE_MAX_BYTES })).toBeNull()
  })
  it('explains what is wrong with other files', () => {
    expect(imageProblem({ type: 'image/gif', size: 10 })).toContain('Only JPG, PNG or WebP')
    expect(imageProblem({ type: 'image/svg+xml', size: 10 })).toContain('Only JPG, PNG or WebP')
    expect(imageProblem({ type: 'image/jpeg', size: 0 })).toContain('empty')
    expect(imageProblem({ type: 'image/jpeg', size: 6_000_000 })).toBe('The photo is too large: 6.0 MB (at most 5 MB).')
  })
})

describe('photo sizes in words', () => {
  it('uses KB below 1 MB, never "0.0 MB"', () => {
    expect(fileSize(2296)).toBe('2 KB')
    expect(fileSize(120)).toBe('1 KB')
    expect(fileSize(850_000)).toBe('850 KB')
    expect(fileSize(2_400_000)).toBe('2.4 MB')
  })
})

describe('the answer about a photo', () => {
  const reply: ImageReply = {
    question: 'What is this?', answer: 'A heat pump outdoor unit.', research_topic: 'How do heat pumps work?',
    failed: false, answered: true,
    offer: { kind: 'image_topic', topic: 'How do heat pumps work?', reason: 'the photo is about this', questions: 5, pages: 3 },
  }
  const show = (r: ImageReply) => renderToStaticMarkup(createElement(ImageReplyView, { reply: r, onResearch: () => {} }))

  it('says it comes from the image, with no web sources, and offers to research the topic', () => {
    const html = show(reply)
    expect(html).toContain('From the image · no web sources')
    expect(html).toContain('A heat pump outdoor unit.')
    expect(html).toContain('Research “How do heat pumps work?”')
    expect(html).toContain('research what the photo shows')
  })
  it('a failed answer says so and offers nothing', () => {
    const html = show({ ...reply, answer: '', answered: false, failed: true, offer: null })
    expect(html).toContain('Could not answer right now')
    expect(html).not.toContain('Research “')
  })
})
