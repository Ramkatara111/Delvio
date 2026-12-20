import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { MAX_PAGES, MAX_QUESTIONS, type ResearchLimits } from '../api'
import { allowanceText, canSend, MODES, researchCost, shouldSend, type Mode } from '../composer'
import type { DailyLimits } from '../api'
import { fileSize, IMAGE_ACCEPT, imageProblem } from '../image'
import { findRecogniser, Listener, type Recogniser } from '../speech'

/** The browser's speech recogniser, if it has one (Chrome, Edge; not Firefox). */
const BROWSER_RECOGNISER = typeof window === 'undefined' ? null : findRecogniser(window)

/** Shown on the microphone button: what voice input does with the audio (privacy note in README.md). */
export const VOICE_PRIVACY =
  'Speak instead of typing (English). Your browser turns the speech into text; Chrome and Edge send the audio to Google or Microsoft to do this.'

interface Props {
  mode: Mode
  onModeChange: (mode: Mode) => void
  onResearch: (topic: string, questions: number, pages: number) => void
  onAsk: (question: string, image?: File) => void // a photo only in Ask mode (9f, D-093)
  limits?: ResearchLimits // the server's limits (settings.toml can change them)
  researchBusy?: boolean // a research is starting or running: Research can't send
  askBusy?: boolean // a question is being answered: Ask can't send
  placeholder?: string // instead of the mode's own, e.g. "Ask a follow-up…" in the chat
  recogniser?: (new () => Recogniser) | null // the browser's by default; tests pass a fake or null
  allowance?: DailyLimits | null // what the user has left today (D-096); null: no limits
}

/**
 * The large rounded input box (9e, D-091): the text area on top; inside the box at
 * the bottom, the Research | Ask switch on the left and, in Research mode, the
 * research size and the send button on the right. Enter sends, Shift+Enter makes
 * a new line.
 */
export default function Composer({ mode, onModeChange, onResearch, onAsk, limits, researchBusy = false, askBusy = false, placeholder, recogniser = BROWSER_RECOGNISER, allowance }: Props) {
  const [text, setText] = useState('')
  const maxQuestions = limits?.maxQuestions ?? MAX_QUESTIONS
  const maxPages = limits?.maxPages ?? MAX_PAGES
  // null = not chosen yet: use the server's limit, which may arrive after the box appears.
  const [chosenQuestions, setQuestions] = useState<number | null>(null)
  const [chosenPages, setPages] = useState<number | null>(null)
  const questions = Math.min(chosenQuestions ?? maxQuestions, maxQuestions)
  const pages = Math.min(chosenPages ?? maxPages, maxPages)

  // Voice input (9f, D-092): while listening, the heard words appear in the box (read-only);
  // afterwards they can be edited before sending.
  const [listening, setListening] = useState(false)
  const [voiceProblem, setVoiceProblem] = useState<string | null>(null)
  const listener = useRef<Listener | null>(null)
  useEffect(() => () => listener.current?.cancel(), []) // the box goes away: stop listening

  function startListening() {
    if (!recogniser) return
    setVoiceProblem(null)
    const session = new Listener(recogniser, text, {
      onText: (heard) => setText(heard.slice(0, MODES[mode].max)),
      onStop: (problem) => {
        listener.current = null
        setListening(false)
        setVoiceProblem(problem)
      },
    })
    try {
      session.start()
      listener.current = session
      setListening(true)
    } catch {
      setVoiceProblem('Voice input could not start. Try again in a moment.')
    }
  }

  function stopListening() {
    listener.current?.stop()
  }

  // A photo for an image question (9f, D-093): checked here, previewed, sent with the question.
  const [image, setImage] = useState<File | null>(null)
  const [imageError, setImageError] = useState<string | null>(null)
  const picker = useRef<HTMLInputElement>(null)
  const preview = useMemo(() => (image ? URL.createObjectURL(image) : null), [image])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview]) // forget the old preview

  function pickImage(file: File | undefined) {
    if (picker.current) picker.current.value = '' // so picking the same file again still counts
    if (!file) return
    const problem = imageProblem(file)
    setImageError(problem)
    if (problem) return
    setImage(file)
    if (mode !== 'ask') onModeChange('ask') // photos are questions: they are answered in Ask
  }

  function changeMode(next: Mode) {
    if (next === 'research') setImage(null) // a research starts from words, not a photo
    setImageError(null)
    onModeChange(next)
  }

  const words = MODES[mode]
  const busy = mode === 'research' ? researchBusy : askBusy
  const withImage = mode === 'ask' && image !== null
  const ready = (withImage || canSend(mode, text)) && !busy && !listening

  function send() {
    if (!ready) return
    if (mode === 'research') onResearch(text.trim(), questions, pages)
    else onAsk(text.trim(), withImage ? image : undefined)
    setText('')
    setImage(null)
  }

  function submit(event: FormEvent) {
    event.preventDefault() // a form would otherwise reload the page
    send()
  }

  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (listening && event.key === 'Escape') {
      event.preventDefault()
      stopListening()
      return
    }
    if (shouldSend(event.key, event.shiftKey, event.nativeEvent.isComposing)) {
      event.preventDefault() // no new line
      send()
    }
  }

  return (
    <form onSubmit={submit} className="w-full">
      <div className="rounded-3xl border border-slate-300 bg-white shadow-sm focus-within:border-blue-500 dark:border-slate-600 dark:bg-slate-900 dark:focus-within:border-blue-400">
        {withImage && preview && (
          <div className="flex items-center gap-3 px-5 pt-4">
            <img src={preview} alt="The photo to ask about" className="h-16 w-16 rounded-lg border border-slate-200 object-cover dark:border-slate-700" />
            <span className="min-w-0 flex-1 truncate text-xs text-slate-600 dark:text-slate-400">
              {image.name} · {fileSize(image.size)}
            </span>
            <button
              type="button"
              onClick={() => setImage(null)}
              aria-label="Remove the photo"
              title="Remove the photo"
              className="rounded-full p-1 text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            >
              ✕
            </button>
          </div>
        )}
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value.slice(0, words.max))}
          onKeyDown={keyDown}
          placeholder={listening ? 'Listening… speak now' : withImage ? 'Ask about the photo, e.g. What plant is this? (or just send)' : mode === 'ask' && placeholder ? placeholder : words.placeholder}
          readOnly={listening}
          aria-label={mode === 'research' ? 'Research topic' : 'Your question'}
          maxLength={words.max}
          rows={2}
          // field-sizing: the box grows with the text (up to max-h), in browsers that support it
          className="block max-h-60 min-h-16 w-full resize-none bg-transparent px-5 pt-4 pb-2 text-base placeholder:text-slate-500 focus:outline-none field-sizing-content dark:placeholder:text-slate-400"
        />
        <div className="flex flex-wrap items-center justify-between gap-2 px-3 pb-3">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => picker.current?.click()}
              title="Add a photo (JPG, PNG or WebP, up to 5 MB) and ask about it"
              aria-label="Add a photo"
              className="rounded-full p-2 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <PlusIcon />
            </button>
            <input ref={picker} type="file" accept={IMAGE_ACCEPT} hidden onChange={(event) => pickImage(event.target.files?.[0])} />
            <ModeSwitch mode={mode} onChange={changeMode} />
          </div>
          <div className="flex items-center gap-2">
            {mode === 'research' && (
              <>
                <NumberChoice label="Sub-questions" short="Questions" value={questions} max={maxQuestions} onChange={setQuestions} />
                <NumberChoice label="Pages per question" short="Pages" value={pages} max={maxPages} onChange={setPages} />
              </>
            )}
            {recogniser && (
              <button
                type="button"
                onClick={listening ? stopListening : startListening}
                title={listening ? 'Stop listening' : VOICE_PRIVACY}
                aria-label={listening ? 'Stop listening' : 'Speak instead of typing'}
                aria-pressed={listening}
                className={`rounded-full p-2 ${listening ? 'animate-pulse bg-red-600 text-white hover:bg-red-700' : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`}
              >
                {listening ? <StopIcon /> : <MicIcon />}
              </button>
            )}
            <button
              type="submit"
              disabled={!ready}
              title={words.send}
              aria-label={words.send}
              className="rounded-full bg-blue-600 p-2 text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300 dark:disabled:bg-slate-700"
            >
              <SendIcon />
            </button>
          </div>
        </div>
      </div>
      {listening && (
        <p role="status" className="mt-2 flex items-center gap-2 px-4 text-sm font-medium text-red-700 dark:text-red-300">
          <span aria-hidden="true" className="h-2 w-2 animate-pulse rounded-full bg-red-600" />
          Listening… speak now. Click the red button (or press Esc) when you're done; you can edit the words before sending.
        </p>
      )}
      {imageError && (
        <p role="alert" className="mt-2 px-4 text-sm text-amber-800 dark:text-amber-300">
          {imageError}
        </p>
      )}
      {voiceProblem && !listening && (
        <p role="alert" className="mt-2 px-4 text-sm text-amber-800 dark:text-amber-300">
          {voiceProblem}
        </p>
      )}
      <p className="mt-2 px-4 text-xs text-slate-500 dark:text-slate-400">
        {mode === 'research'
          ? researchCost(questions, pages)
          : withImage
            ? 'The photo goes to Gemini with your question (1 call) and is not saved.'
            : 'Answers use only your saved research, with a source for every sentence.'}
        {' '}Enter sends, Shift+Enter makes a new line.
        {allowanceText(allowance, mode) && <span className="block">{allowanceText(allowance, mode)}</span>}
      </p>
    </form>
  )
}

/** The small Research | Ask switch inside the box: two buttons, the chosen one filled. */
function ModeSwitch({ mode, onChange }: { mode: Mode; onChange: (mode: Mode) => void }) {
  return (
    <div role="group" aria-label="Mode" className="flex rounded-full bg-slate-100 p-0.5 text-sm dark:bg-slate-800">
      {(['research', 'ask'] as const).map((name) => (
        <button
          key={name}
          type="button"
          onClick={() => onChange(name)}
          aria-pressed={mode === name}
          className={`rounded-full px-3 py-1 font-medium ${mode === name ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-600 dark:text-white' : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100'}`}
        >
          {name === 'research' ? 'Research' : 'Ask'}
        </button>
      ))}
    </div>
  )
}

/** A small number picker; the visible word is short, the full name is read out. */
function NumberChoice(props: { label: string; short: string; value: number; max: number; onChange: (n: number) => void }) {
  return (
    <label className="flex items-center gap-1 text-xs text-slate-600 dark:text-slate-400" title={props.label}>
      <span aria-hidden="true">{props.short}</span>
      <select
        value={props.value}
        aria-label={props.label}
        onChange={(event) => props.onChange(Number(event.target.value))}
        className="rounded-md border border-slate-300 bg-white px-1.5 py-1 text-slate-800 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
      >
        {Array.from({ length: props.max }, (_, i) => i + 1).map((n) => (
          <option key={n} value={n}>
            {n}
          </option>
        ))}
      </select>
    </label>
  )
}

/** A plus sign: "add a photo". */
function PlusIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" aria-hidden="true" data-icon="plus">
      <path d="M12 5v14M5 12h14" />
    </svg>
  )
}

/** An outline microphone. */
function MicIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" data-icon="mic">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  )
}

/** A filled square: "stop". */
function StopIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" data-icon="stop">
      <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />
    </svg>
  )
}

/** An arrow pointing up: "send". */
function SendIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 19V5M5 12l7-7 7 7" />
    </svg>
  )
}
