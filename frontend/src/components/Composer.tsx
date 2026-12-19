import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { MAX_PAGES, MAX_QUESTIONS, type ResearchLimits } from '../api'
import { canSend, MODES, researchCost, shouldSend, type Mode } from '../composer'

interface Props {
  mode: Mode
  onModeChange: (mode: Mode) => void
  onResearch: (topic: string, questions: number, pages: number) => void
  onAsk: (question: string) => void
  limits?: ResearchLimits // the server's limits (settings.toml can change them)
  researchBusy?: boolean // a research is starting or running: Research can't send
  askBusy?: boolean // a question is being answered: Ask can't send
  placeholder?: string // instead of the mode's own, e.g. "Ask a follow-up…" in the chat
}

/**
 * The large rounded input box (9e, D-091): the text area on top; inside the box at
 * the bottom, the Research | Ask switch on the left and, in Research mode, the
 * research size and the send button on the right. Enter sends, Shift+Enter makes
 * a new line.
 */
export default function Composer({ mode, onModeChange, onResearch, onAsk, limits, researchBusy = false, askBusy = false, placeholder }: Props) {
  const [text, setText] = useState('')
  const maxQuestions = limits?.maxQuestions ?? MAX_QUESTIONS
  const maxPages = limits?.maxPages ?? MAX_PAGES
  // null = not chosen yet: use the server's limit, which may arrive after the box appears.
  const [chosenQuestions, setQuestions] = useState<number | null>(null)
  const [chosenPages, setPages] = useState<number | null>(null)
  const questions = Math.min(chosenQuestions ?? maxQuestions, maxQuestions)
  const pages = Math.min(chosenPages ?? maxPages, maxPages)

  const words = MODES[mode]
  const busy = mode === 'research' ? researchBusy : askBusy
  const ready = canSend(mode, text) && !busy

  function send() {
    if (!ready) return
    if (mode === 'research') onResearch(text.trim(), questions, pages)
    else onAsk(text.trim())
    setText('')
  }

  function submit(event: FormEvent) {
    event.preventDefault() // a form would otherwise reload the page
    send()
  }

  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (shouldSend(event.key, event.shiftKey, event.nativeEvent.isComposing)) {
      event.preventDefault() // no new line
      send()
    }
  }

  return (
    <form onSubmit={submit} className="w-full">
      <div className="rounded-3xl border border-slate-300 bg-white shadow-sm focus-within:border-blue-500 dark:border-slate-600 dark:bg-slate-900 dark:focus-within:border-blue-400">
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value.slice(0, words.max))}
          onKeyDown={keyDown}
          placeholder={mode === 'ask' && placeholder ? placeholder : words.placeholder}
          aria-label={mode === 'research' ? 'Research topic' : 'Your question'}
          maxLength={words.max}
          rows={2}
          // field-sizing: the box grows with the text (up to max-h), in browsers that support it
          className="block max-h-60 min-h-16 w-full resize-none bg-transparent px-5 pt-4 pb-2 text-base placeholder:text-slate-500 focus:outline-none field-sizing-content dark:placeholder:text-slate-400"
        />
        <div className="flex flex-wrap items-center justify-between gap-2 px-3 pb-3">
          <ModeSwitch mode={mode} onChange={onModeChange} />
          <div className="flex items-center gap-2">
            {mode === 'research' && (
              <>
                <NumberChoice label="Sub-questions" short="Questions" value={questions} max={maxQuestions} onChange={setQuestions} />
                <NumberChoice label="Pages per question" short="Pages" value={pages} max={maxPages} onChange={setPages} />
              </>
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
      <p className="mt-2 px-4 text-xs text-slate-500 dark:text-slate-400">
        {mode === 'research' ? researchCost(questions, pages) : 'Answers use only your saved research, with a source for every sentence.'}
        {' '}Enter sends, Shift+Enter makes a new line.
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

/** An arrow pointing up: "send". */
function SendIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 19V5M5 12l7-7 7 7" />
    </svg>
  )
}
