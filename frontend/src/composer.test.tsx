import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import Composer from './components/Composer'
import StartScreen from './components/StartScreen'
import { canSend, MODES, researchCost, shouldSend } from './composer'

const noop = () => {}
const box = (mode: 'research' | 'ask', extra = {}) =>
  renderToStaticMarkup(
    <Composer mode={mode} onModeChange={noop} onResearch={noop} onAsk={noop} limits={{ maxQuestions: 4, maxPages: 2 }} {...extra} />,
  )

describe('the input box rules', () => {
  it('sends on Enter, but not with Shift or while a word is being composed', () => {
    expect(shouldSend('Enter', false, false)).toBe(true)
    expect(shouldSend('Enter', true, false)).toBe(false) // Shift+Enter: new line
    expect(shouldSend('Enter', false, true)).toBe(false) // an input method confirming a word
    expect(shouldSend('a', false, false)).toBe(false)
  })
  it('needs a few letters, ignoring spaces, per mode', () => {
    expect(canSend('research', '  ab ')).toBe(false)
    expect(canSend('research', 'abc')).toBe(true)
    expect(canSend('ask', 'ok')).toBe(true)
    expect(canSend('ask', ' a ')).toBe(false)
  })
  it('estimates the quota a research uses', () => {
    expect(researchCost(5, 3)).toBe('Uses free quota: about 5-12 web searches and 26+ Gemini calls.')
    expect(researchCost(2, 2)).toBe('Uses free quota: about 2-6 web searches and 9+ Gemini calls.')
  })
})

describe('the input box', () => {
  it('shows the Research | Ask switch with the chosen mode pressed', () => {
    const html = box('research')
    expect(html).toContain('aria-label="Mode"')
    expect(html).toMatch(/aria-pressed="true"[^>]*>Research</)
    expect(html).toMatch(/aria-pressed="false"[^>]*>Ask</)
  })
  it('has the research size, limited by the server, only in Research mode', () => {
    const research = box('research')
    expect(research).toContain('aria-label="Sub-questions"')
    expect(research).toContain('aria-label="Pages per question"')
    expect(research.match(/<option/g)).toHaveLength(4 + 2) // the server's limits
    const ask = box('ask')
    expect(ask).not.toContain('Sub-questions')
    expect(ask).toContain(MODES.ask.placeholder)
  })
  it('starts with the send button disabled (empty box)', () => {
    expect(box('research')).toMatch(/disabled=""[^>]*aria-label="Start research"|aria-label="Start research"[^>]*disabled=""/)
  })
})

describe('the start screen', () => {
  it('shows the heading for the mode in the centre, and a hint when nothing is saved', () => {
    const props = { mode: 'research' as const, onModeChange: noop, onResearch: noop, onAsk: noop }
    expect(renderToStaticMarkup(<StartScreen {...props} hasResearch />)).toContain('What should we research?')
    expect(renderToStaticMarkup(<StartScreen {...props} mode="ask" hasResearch />)).toContain('What would you like to know?')
    expect(renderToStaticMarkup(<StartScreen {...props} hasResearch />)).not.toContain('Nothing has been researched yet')
    expect(renderToStaticMarkup(<StartScreen {...props} hasResearch={false} />)).toContain('Nothing has been researched yet')
  })
})
