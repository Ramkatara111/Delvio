/**
 * The big input box's small rules (9e, D-091), kept apart so they can be tested.
 * One box, two modes: Research (start a research run) and Ask (a question about
 * the saved research).
 */

export type Mode = 'research' | 'ask'

/** Per mode: the shortest and longest text the server accepts, and the words on screen. */
export const MODES: Record<Mode, { min: number; max: number; heading: string; placeholder: string; send: string }> = {
  research: {
    min: 3,
    max: 300,
    heading: 'What should we research?',
    placeholder: 'e.g. Tell me everything about solar power in Germany',
    send: 'Start research',
  },
  ask: {
    min: 2,
    max: 500,
    heading: 'What would you like to know?',
    placeholder: 'Ask about your saved research, e.g. Who founded DeepSeek?',
    send: 'Ask',
  },
}

/** True if this text may be sent in this mode (long enough once spaces are trimmed). */
export function canSend(mode: Mode, text: string): boolean {
  return text.trim().length >= MODES[mode].min
}

/**
 * Should this key press send? Enter sends; Shift+Enter makes a new line. While an
 * input method is still composing a word (e.g. typing Hindi or Chinese), Enter
 * confirms the word and must not send.
 */
export function shouldSend(key: string, shiftKey: boolean, isComposing: boolean): boolean {
  return key === 'Enter' && !shiftKey && !isComposing
}

/** Rough free-quota cost of a research, from the agent's limits: 1-3 searches per
 *  question (at most 12 per run); 1 Gemini call per page, plus 1 reflection and
 *  1 report section per question, plus 1 summary. */
export function researchCost(questions: number, pages: number): string {
  return `Uses free quota: about ${questions}-${Math.min(12, questions * 3)} web searches and ${questions * (pages + 2) + 1}+ Gemini calls.`
}

/** What the user has left today (D-096), for the line under the input box; '' without limits. */
export function allowanceText(limits: { research: { left: number }; question: { left: number } } | null | undefined, mode: Mode): string {
  if (!limits) return ''
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
  if (mode === 'research') {
    const left = limits.research.left
    return left > 0 ? `Today you can start ${plural(left, 'more research run')}.` : 'No research runs left today (more from midnight Pacific time).'
  }
  const left = limits.question.left
  return left > 0 ? `Today you can ask ${plural(left, 'more question')}.` : 'No questions left today (more from midnight Pacific time).'
}

