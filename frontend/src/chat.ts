// Turning a reply from /api/ask into what the chat shows (pure logic, unit-tested).
import type { AskReply } from './api'

/** How a reply is shown: an answer, "I don't know", or "could not answer right now". */
export interface ReplyLook {
  kind: 'answer' | 'unknown' | 'failed'
  headline: string // "" for an answer
  detail: string
}

export const IDK = "I don't know from the saved research."

/** The same wording as the command line (qa/answer.py format_answer). */
export function replyLook(reply: AskReply): ReplyLook {
  if (reply.reason === 'failed') {
    const problem = reply.problems.find((p) => p.startsWith('answering failed')) ?? 'unknown error'
    return { kind: 'failed', headline: 'Could not answer right now', detail: problem }
  }
  if (reply.reason === 'nothing_relevant') {
    return {
      kind: 'unknown',
      headline: IDK,
      detail: `Nothing in it is about this question (closest match: similarity ${reply.best_similarity.toFixed(2)}).`,
    }
  }
  if (reply.reason === 'not_in_passages') {
    const missing = reply.missing ? ` Missing: ${reply.missing}` : ''
    return { kind: 'unknown', headline: IDK, detail: `The closest saved research is related but doesn't answer this question.${missing}` }
  }
  return { kind: 'answer', headline: '', detail: reply.missing ? `Not covered by the saved research: ${reply.missing}` : '' }
}

/** The rewritten question, if a follow-up was understood differently from how it was typed. */
export function understoodAs(reply: AskReply): string | null {
  return reply.asked && reply.asked !== reply.question ? reply.question : null
}

/** "blog.python.org" from a URL. */
export function website(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
