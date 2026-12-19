/**
 * Voice input (9f, D-092): the browser's own speech recognition (the Web Speech API).
 *
 * Free, no new API key and no quota: the browser turns speech into text. But it is
 * not on this computer only: Chrome sends the audio to Google's servers to do it
 * (Edge to Microsoft's), which the privacy note in README.md says. Firefox has none,
 * so there the microphone button is hidden.
 *
 * TypeScript knows the error codes but not the recogniser itself, so the small
 * part we use is described here.
 */

/** The part of the browser's recogniser we use. */
export interface Recogniser {
  lang: string
  continuous: boolean // keep listening through pauses, until stopped
  interimResults: boolean // also report words it isn't sure of yet (shown greyed while speaking)
  onresult: ((event: RecognitionEvent) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}

/** One recognised piece of speech: its best guess, and whether it is final. */
export interface RecognitionEvent {
  resultIndex: number
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>
}

type RecogniserClass = new () => Recogniser

/** The browser's recogniser, or null if it has none (e.g. Firefox). Chrome and Edge still use the old "webkit" name. */
export function findRecogniser(win: object): RecogniserClass | null {
  const w = win as { SpeechRecognition?: RecogniserClass; webkitSpeechRecognition?: RecogniserClass }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

/** English only for now (CLAUDE.md). */
export const SPEECH_LANGUAGE = 'en-US'

/**
 * Split what the recogniser has heard so far into the settled words and the words
 * it may still change. Each event carries every piece of this listening session.
 */
export function heardSoFar(event: RecognitionEvent): { final: string; interim: string } {
  let final = ''
  let interim = ''
  for (let i = 0; i < event.results.length; i++) {
    const piece = event.results[i]
    if (piece.isFinal) final += piece[0].transcript
    else interim += piece[0].transcript
  }
  return { final: tidy(final), interim: tidy(interim) }
}

/** Put what was heard after what was already typed, with one space between, as the user can edit it before sending. */
export function joinText(typed: string, heard: string): string {
  const said = tidy(heard)
  if (!said) return typed
  if (!typed.trim()) return capitalise(said)
  return `${typed.replace(/\s+$/, '')} ${said}`
}

/** A clear sentence for each way listening can fail; null when it isn't worth a message. */
export function speechErrorMessage(code: string): string | null {
  switch (code) {
    case 'aborted':
      return null // we stopped it ourselves
    case 'no-speech':
      return "Didn't hear anything. Click the microphone and speak again."
    case 'not-allowed':
    case 'service-not-allowed':
      return 'The browser was not allowed to use the microphone. Allow it in the address bar (the camera/microphone icon), then try again.'
    case 'audio-capture':
      return 'No microphone was found. Plug one in or check Windows sound settings, then try again.'
    case 'network':
      return "Voice input needs the internet: the browser sends the audio to its provider to turn it into text."
    case 'language-not-supported':
      return "This browser can't recognise English speech."
    default:
      return `Voice input stopped (${code}).`
  }
}

/** What the input box hears from a listening session. */
export interface ListenerEvents {
  onText: (text: string, settled: boolean) => void // the box's whole text: what was typed plus what was heard
  onStop: (problem: string | null) => void // listening ended, with a message if it failed
}

/**
 * One listening session: starts the recogniser, turns its results into the box's
 * text (what was typed before + what was heard), and reports when it ends. Plain
 * code, apart from React, so tests can drive it with a fake recogniser.
 */
export class Listener {
  private recogniser: Recogniser
  private heard = ''
  private problem: string | null = null
  private typed: string
  private events: ListenerEvents

  constructor(Recogniser: RecogniserClass, typed: string, events: ListenerEvents) {
    this.typed = typed
    this.events = events
    this.recogniser = new Recogniser()
    this.recogniser.lang = SPEECH_LANGUAGE
    this.recogniser.continuous = true
    this.recogniser.interimResults = true
    this.recogniser.onresult = (event) => {
      const { final, interim } = heardSoFar(event)
      this.heard = final
      // While speaking: the settled words plus the guess so far; the guess may still change.
      this.events.onText(joinText(this.typed, [final, interim].filter(Boolean).join(' ')), !interim)
    }
    this.recogniser.onerror = (event) => {
      this.problem = speechErrorMessage(event.error)
    }
    this.recogniser.onend = () => {
      // Keep only the settled words; a guess that never became final is dropped.
      this.events.onText(joinText(this.typed, this.heard), true)
      this.events.onStop(this.problem)
    }
  }

  start(): void {
    this.recogniser.start()
  }

  /** Stop listening; the recogniser still delivers what it heard, then ends. */
  stop(): void {
    this.recogniser.stop()
  }

  /** Stop at once and ignore anything still on its way (e.g. the box is closing). */
  cancel(): void {
    this.recogniser.onresult = null
    this.recogniser.onend = null
    this.recogniser.abort()
  }
}

/** One space between words, none at the ends. */
function tidy(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}
