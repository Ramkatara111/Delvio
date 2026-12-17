import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { AskReply } from './api'
import { IDK, replyLook, understoodAs, website } from './chat'
import ChatReply from './components/ChatReply'

function reply(extra: Partial<AskReply> = {}): AskReply {
  return {
    question: 'Who founded DeepSeek?', asked: 'Who founded DeepSeek?', sentences: [], sources: [], passages: [],
    missing: '', problems: [], best_similarity: 0.8, reason: '', answered: false, conversation_id: 'c1', turn: 1,
    route: { action: 'answer', reason: 'a question' }, offer: null, ...extra,
  }
}

const ANSWERED = reply({
  answered: true,
  sentences: [
    { text: 'DeepSeek was founded by Liang Wenfeng.', source_ids: [1, 2], unverified: [] },
    { text: 'It was founded in 2024.', source_ids: [2], unverified: ['2024'] },
  ],
  sources: [
    { id: 1, url: 'https://www.reuters.com/a', title: 'Reuters story', reliability: 'high', source_type: 'news', other_urls: [] },
    { id: 2, url: 'https://blog.example.com/b', title: 'A blog', reliability: 'low', source_type: 'blog', other_urls: [] },
  ],
})

describe('replyLook', () => {
  it('words the three kinds of reply like the command line', () => {
    expect(replyLook(ANSWERED).kind).toBe('answer')
    expect(replyLook(reply({ reason: 'nothing_relevant', best_similarity: 0.19 }))).toEqual({
      kind: 'unknown', headline: IDK, detail: 'Nothing in it is about this question (closest match: similarity 0.19).',
    })
    expect(replyLook(reply({ reason: 'not_in_passages', missing: 'the CEO of OpenAI' })).detail).toContain(
      'Missing: the CEO of OpenAI',
    )
    const failed = replyLook(reply({ reason: 'failed', problems: ['answering failed: LLMQuotaError: used up'] }))
    expect(failed).toEqual({ kind: 'failed', headline: 'Could not answer right now', detail: 'answering failed: LLMQuotaError: used up' })
  })

  it('shows a rewritten follow-up, and websites without www', () => {
    expect(understoodAs(reply({ asked: 'and where?', question: 'Where is DeepSeek based?' }))).toBe('Where is DeepSeek based?')
    expect(understoodAs(ANSWERED)).toBeNull()
    expect(website('https://www.reuters.com/a')).toBe('reuters.com')
  })
})

describe('ChatReply', () => {
  const html = (r: AskReply) => renderToStaticMarkup(<ChatReply reply={r} messageId="m1" onResearch={() => {}} />)

  it('links each citation to its source in this message', () => {
    const out = html(ANSWERED)
    expect(out).toContain('href="#m1-source-2"')
    expect(out).toContain('id="m1-source-2"')
    expect(out).toContain('check: 2024')
    expect(out).toContain('reliability low')
    expect(out).toContain('target="_blank" rel="noopener noreferrer"')
  })

  it('offers research only as a button', () => {
    const out = html(reply({
      reason: 'nothing_relevant',
      offer: { kind: 'missing_answer', topic: 'capital of Australia', reason: 'x', questions: 3, pages: 2 },
    }))
    expect(out).toContain('Research “capital of Australia”')
    expect(out).toContain('3 sub-questions × 2 pages')
  })
})
