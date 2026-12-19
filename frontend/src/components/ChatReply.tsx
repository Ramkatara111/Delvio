import type { MouseEvent } from 'react'
import type { AskReply, ResearchOffer } from '../api'
import { replyLook, understoodAs, website } from '../chat'
import { HIGHLIGHT_CLASSES } from '../theme'

interface Props {
  reply: AskReply
  messageId: string // unique per message, so its source ids don't clash with other messages
  onResearch?: (offer: ResearchOffer) => void
}

/** One answer: its sentences with [n] citations, any "check" marks, its sources, and a research offer. */
export default function ChatReply({ reply, messageId, onResearch }: Props) {
  const look = replyLook(reply)
  const rewritten = understoodAs(reply)
  const sourceId = (n: number) => `${messageId}-source-${n}`

  function jump(event: MouseEvent, n: number) {
    event.preventDefault()
    const item = document.getElementById(sourceId(n))
    item?.scrollIntoView({ block: 'nearest' })
    item?.classList.add(...HIGHLIGHT_CLASSES)
    setTimeout(() => item?.classList.remove(...HIGHLIGHT_CLASSES), 1500)
  }

  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 text-sm">
      {rewritten && <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Understood as: {rewritten}</p>}

      {look.kind === 'answer' ? (
        <p className="leading-relaxed text-slate-800 dark:text-slate-200">
          {reply.sentences.map((sentence, i) => (
            <span key={i}>
              {sentence.text}{' '}
              {sentence.source_ids.map((n) => (
                <a key={n} href={`#${sourceId(n)}`} onClick={(event) => jump(event, n)} className="font-medium text-blue-700 dark:text-blue-400">
                  [{n}]
                </a>
              ))}
              {sentence.unverified.length > 0 && (
                <span className="ml-1 rounded bg-amber-100 dark:bg-amber-900/40 px-1 text-xs text-amber-900 dark:text-amber-200" title="A number not found in its sources">
                  check: {sentence.unverified.join(', ')}
                </span>
              )}{' '}
            </span>
          ))}
        </p>
      ) : (
        <div className={look.kind === 'failed' ? 'text-red-800 dark:text-red-300' : 'text-slate-800 dark:text-slate-200'}>
          <p className="font-medium">{look.headline}</p>
          <p className="mt-1 text-slate-600 dark:text-slate-400">{look.detail}</p>
        </div>
      )}
      {look.kind === 'answer' && look.detail && <p className="mt-2 text-slate-600 dark:text-slate-400">{look.detail}</p>}

      {reply.sources.length > 0 && (
        <ol className="mt-3 space-y-1 border-t border-slate-100 dark:border-slate-800 pt-2 text-xs text-slate-600 dark:text-slate-400">
          {reply.sources.map((source) => (
            <li key={source.id} id={sourceId(source.id)} className="rounded px-1 transition-colors">
              [{source.id}]{' '}
              <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-blue-700 dark:text-blue-400 hover:underline">
                {source.title || source.url}
              </a>{' '}
              — {website(source.url)}
              {source.reliability && ` (${[source.source_type, `reliability ${source.reliability}`].filter(Boolean).join(', ')})`}
            </li>
          ))}
        </ol>
      )}

      {reply.offer && onResearch && <OfferBox offer={reply.offer} onResearch={onResearch} />}
    </div>
  )
}

export function OfferBox({ offer, onResearch }: { offer: ResearchOffer; onResearch: (offer: ResearchOffer) => void }) {
  const text =
    offer.kind === 'new_topic'
      ? `This looks like a new topic (${offer.reason}).`
      : offer.kind === 'image_topic'
        ? 'Want a full report with web sources? The agent can research what the photo shows.'
        : 'The saved research has no answer to this. The agent can research it on the web.'
  return (
    <div className="mt-3 rounded-md border border-blue-200 dark:border-blue-900 bg-blue-50 dark:bg-blue-950/40 p-3">
      <p className="text-slate-700 dark:text-slate-300">{text}</p>
      <button
        onClick={() => onResearch(offer)}
        className="mt-2 rounded-md bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700"
      >
        Research “{offer.topic}”
      </button>
      <span className="ml-2 text-xs text-slate-500 dark:text-slate-400">
        {offer.questions} sub-questions × {offer.pages} pages · uses free quota
      </span>
    </div>
  )
}
