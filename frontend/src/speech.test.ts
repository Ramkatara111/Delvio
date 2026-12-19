import { describe, expect, it } from 'vitest'
import { findRecogniser, heardSoFar, joinText, Listener, speechErrorMessage, type RecognitionEvent, type Recogniser } from './speech'

/** A fake recogniser the test drives by hand: say(), fail(), end(). */
class FakeRecogniser implements Recogniser {
  static last: FakeRecogniser
  lang = ''
  continuous = false
  interimResults = false
  onresult: ((event: RecognitionEvent) => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  onend: (() => void) | null = null
  started = false
  aborted = false
  constructor() {
    FakeRecogniser.last = this
  }
  start() { this.started = true }
  stop() { this.onend?.() }
  abort() { this.aborted = true; this.onend?.() }
  say(...pieces: [string, boolean][]) {
    this.onresult?.(event(...pieces))
  }
}

const event = (...pieces: [string, boolean][]): RecognitionEvent => ({
  resultIndex: 0,
  results: pieces.map(([transcript, isFinal]) => ({ isFinal, 0: { transcript } })),
})

describe('voice input rules', () => {
  it('finds the browser recogniser under either name, or none', () => {
    expect(findRecogniser({})).toBeNull()
    expect(findRecogniser({ webkitSpeechRecognition: FakeRecogniser })).toBe(FakeRecogniser)
    expect(findRecogniser({ SpeechRecognition: FakeRecogniser })).toBe(FakeRecogniser)
  })
  it('splits settled words from the words still being guessed', () => {
    expect(heardSoFar(event([' who founded', true], [' deep  seek', false]))).toEqual({ final: 'who founded', interim: 'deep seek' })
  })
  it('adds what was heard after what was typed, with one space', () => {
    expect(joinText('', 'who founded deepseek')).toBe('Who founded deepseek')
    expect(joinText('Tell me about  ', 'solar power')).toBe('Tell me about solar power')
    expect(joinText('Already typed', '   ')).toBe('Already typed')
  })
  it('explains each problem in plain words, and stays quiet when we stopped it', () => {
    expect(speechErrorMessage('aborted')).toBeNull()
    expect(speechErrorMessage('not-allowed')).toContain('allowed to use the microphone')
    expect(speechErrorMessage('no-speech')).toContain("Didn't hear anything")
    expect(speechErrorMessage('network')).toContain('needs the internet')
    expect(speechErrorMessage('something-new')).toBe('Voice input stopped (something-new).')
  })
})

describe('a listening session', () => {
  function session(typed = '') {
    const texts: [string, boolean][] = []
    const stops: (string | null)[] = []
    const listener = new Listener(FakeRecogniser, typed, { onText: (t, s) => texts.push([t, s]), onStop: (p) => stops.push(p) })
    listener.start()
    return { listener, texts, stops, fake: FakeRecogniser.last }
  }

  it('listens in English, through pauses, with live guesses', () => {
    const { fake } = session()
    expect(fake.started).toBe(true)
    expect(fake.lang).toBe('en-US')
    expect(fake.continuous).toBe(true)
    expect(fake.interimResults).toBe(true)
  })
  it('shows the words live, keeps only settled ones at the end, after what was typed', () => {
    const { listener, texts, stops, fake } = session('Research')
    fake.say(['heat pumps', false])
    fake.say(['heat pumps', true], [' in winter', false])
    listener.stop()
    expect(texts).toEqual([
      ['Research heat pumps', false],
      ['Research heat pumps in winter', false],
      ['Research heat pumps', true], // the unfinished guess "in winter" is dropped
    ])
    expect(stops).toEqual([null])
  })
  it('reports a problem when listening fails', () => {
    const { stops, fake } = session()
    fake.onerror?.({ error: 'not-allowed' })
    fake.onend?.()
    expect(stops[0]).toContain('microphone')
  })
  it('cancel stops at once and reports nothing more', () => {
    const { listener, texts, stops, fake } = session()
    listener.cancel()
    expect(fake.aborted).toBe(true)
    expect(texts).toEqual([])
    expect(stops).toEqual([])
  })
})
