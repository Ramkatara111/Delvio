import { useState, type FormEvent } from 'react'
import { MAX_PAGES, MAX_QUESTIONS, type ResearchLimits } from '../api'

interface Props {
  disabled: boolean
  limits?: ResearchLimits // the server's limits (settings.toml can change them)
  onStart: (topic: string, questions: number, pages: number) => void
}

/** Topic box, research size, and the Research button. */
export default function ResearchForm({ disabled, limits, onStart }: Props) {
  const [topic, setTopic] = useState('')
  const maxQuestions = limits?.maxQuestions ?? MAX_QUESTIONS
  const maxPages = limits?.maxPages ?? MAX_PAGES
  // null = not chosen yet: use the server's limit, which may arrive after the form appears.
  const [chosenQuestions, setQuestions] = useState<number | null>(null)
  const [chosenPages, setPages] = useState<number | null>(null)
  const questions = Math.min(chosenQuestions ?? maxQuestions, maxQuestions)
  const pages = Math.min(chosenPages ?? maxPages, maxPages)
  const tooShort = topic.trim().length < 3

  function submit(event: FormEvent) {
    event.preventDefault() // a form would otherwise reload the page
    if (!tooShort && !disabled) onStart(topic.trim(), questions, pages)
  }

  return (
    <form onSubmit={submit} className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4">
      <label htmlFor="topic" className="text-sm font-medium">
        What should the agent research?
      </label>
      <div className="mt-2 flex gap-2">
        <input
          id="topic"
          value={topic}
          onChange={(event) => setTopic(event.target.value)}
          placeholder="e.g. Tell me everything about solar power in Germany"
          maxLength={300}
          disabled={disabled}
          className="min-w-0 flex-1 rounded-md border border-slate-300 dark:border-slate-600 px-3 py-2 focus:border-blue-500 dark:focus:border-blue-400 focus:outline-none disabled:bg-slate-100 dark:disabled:bg-slate-800"
        />
        <button
          type="submit"
          disabled={disabled || tooShort}
          className="rounded-md bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300 dark:disabled:bg-slate-700"
        >
          Research
        </button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-slate-600 dark:text-slate-400">
        <NumberChoice label="Sub-questions" value={questions} max={maxQuestions} onChange={setQuestions} disabled={disabled} />
        <NumberChoice label="Pages per question" value={pages} max={maxPages} onChange={setPages} disabled={disabled} />
        {/* Rough cost, from the agent's limits: 1-3 searches per question (at most 12 per run);
            1 Gemini call per page read, 1 reflection and 1 report section per question, +1 summary. */}
        <span className="text-slate-500 dark:text-slate-400">
          Uses free quota: about {questions}-{Math.min(12, questions * 3)} web searches and{' '}
          {questions * (pages + 2) + 1}+ Gemini calls.
        </span>
      </div>
    </form>
  )
}

function NumberChoice(props: { label: string; value: number; max: number; disabled: boolean; onChange: (n: number) => void }) {
  return (
    <label className="flex items-center gap-2">
      {props.label}
      <select
        value={props.value}
        disabled={props.disabled}
        onChange={(event) => props.onChange(Number(event.target.value))}
        className="rounded-md border border-slate-300 dark:border-slate-600 px-2 py-1"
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
