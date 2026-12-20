import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import Composer from './components/Composer'
import StartScreen from './components/StartScreen'
import { canSend, MODES, researchCost, shouldSend } from './composer'
import type { Job } from './api'
import ChatPage from './components/ChatPage'
import ResearchPage from './components/ResearchPage'
import type { ChatState } from './useChat'
import type { ResearchJobState } from './useResearchJob'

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

describe('after sending (9e)', () => {
  const job = (extra: Partial<Job> = {}): Job => ({
    id: 'j1', topic: 'Bees', questions: 2, pages: 2, status: 'done', error: '', started: '', finished: '',
    event_count: 0, events: [],
    result: { topic: 'Bees', run_name: 'r', sources: 4, notes_added: 9, chunks_added: 20, report_name: 'r', summary: ['Bees fly.'] },
    ...extra,
  })
  const research = (j: Job | null): ResearchJobState => ({
    job: j, events: [], error: '', notice: '', connection: 'ok', starting: false, start: async () => {}, reset: () => {},
  })

  it('shows a finished research with its progress folded and the report below', () => {
    const html = renderToStaticMarkup(<ResearchPage research={research(job())} />)
    expect(html).toContain('Research finished')
    expect(html).toContain('<details')
    expect(html).toContain('What the agent did')
    expect(html).toContain('Loading the report') // the report itself, fetched once on screen
    expect(html).not.toContain('Open the report')
    expect(html).not.toContain('← Back') // no Back link under a research
  })
  it('shows only the live progress while it runs, and no report for a failed research', () => {
    const running = renderToStaticMarkup(<ResearchPage research={research(job({ status: 'running', result: null }))} />)
    expect(running).not.toContain('<details')
    expect(running).not.toContain('Loading the report')
    const failed = renderToStaticMarkup(<ResearchPage research={research(job({ status: 'failed', error: 'No quota', result: null }))} />)
    expect(failed).toContain('No quota')
    expect(failed).not.toContain('Loading the report')
  })
  it('puts the chat input box at the bottom, asking for a follow-up', () => {
    const chat: ChatState = {
      messages: [{ id: 'm1', question: 'Who founded it?', error: 'Server offline' }], waiting: false, send: async () => {}, reset: () => {},
    }
    const html = renderToStaticMarkup(
      <ChatPage chat={chat} composer={{ mode: 'ask', onModeChange: noop, onResearch: noop, onAsk: noop }} />,
    )
    expect(html.indexOf('Who founded it?')).toBeLessThan(html.indexOf('Ask a follow-up'))
    expect(html).toContain('sticky bottom-0')
    expect(html).toContain('New conversation')
    expect(html).toContain('aria-label="Mode"') // the switch is in the bottom box too
  })
})

describe('voice input in the box (9f)', () => {
  class Fake {
    lang = ''; continuous = false; interimResults = false
    onresult = null; onerror = null; onend = null
    start() {} stop() {} abort() {}
  }
  it('shows the microphone, with the privacy note as its tooltip, when the browser can recognise speech', () => {
    const html = box('research', { recogniser: Fake })
    expect(html).toContain('aria-label="Speak instead of typing"')
    expect(html).toContain('data-icon="mic"')
    expect(html).toContain('send the audio to Google or Microsoft')
  })
  it('hides the microphone in browsers without speech recognition (e.g. Firefox)', () => {
    const html = box('ask', { recogniser: null })
    expect(html).not.toContain('Speak instead of typing')
    expect(html).not.toContain('data-icon="mic"')
  })
})

describe('the photo button (9f)', () => {
  it('shows a "+" to add a photo in both modes, accepting only JPG, PNG and WebP', () => {
    for (const mode of ['research', 'ask'] as const) {
      const html = box(mode)
      expect(html).toContain('aria-label="Add a photo"')
      expect(html).toContain('accept="image/jpeg,image/png,image/webp"')
    }
  })
})


describe('the input box under a research (like a chat app)', () => {
  const job: Job = {
    id: 'j1', topic: 'Frogs', questions: 1, pages: 1, status: 'failed', error: 'made up', started: '', finished: '',
    event_count: 0, events: [], result: null,
  }
  const research = { job, events: [], error: '', notice: '', connection: 'ok' as const, starting: false, start: async () => {}, reset: () => {} }
  const composer = { mode: 'research' as const, onModeChange: () => {}, onResearch: () => {}, onAsk: () => {} }

  it('shows the box at the bottom of a finished research', () => {
    const html = renderToStaticMarkup(<ResearchPage research={research} composer={composer} />)
    expect(html).toContain('<textarea')
    expect(html).toContain('sticky bottom-0')
  })

  it('has no box when none is given', () => {
    expect(renderToStaticMarkup(<ResearchPage research={research} />)).not.toContain('<textarea')
  })
})
