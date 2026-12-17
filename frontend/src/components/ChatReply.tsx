import type { MouseEvent } from 'react'
import type { AskReply, ResearchOffer } from '../api'
import { replyLook, understoodAs, website } from '../chat'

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
    item?.classList.add('bg-yellow-100')
    setTimeout(() => item?.classList.remove('bg-yellow-100'), 1500)
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
      {rewritten && <p className="mb-2 text-xs text-slate-500">Understood as: {rewritten}</p>}

      {look.kind === 'answer' ? (
        <p className="leading-relaxed text-slate-800">
          {reply.sentences.map((sentence, i) => (
            <span key={i}>
              {sentence.text}{' '}
              {sentence.source_ids.map((n) => (
                <a key={n} href={`#${sourceId(n)}`} onClick={(event) => jump(event, n)} className="font-medium text-blue-700">
                  [{n}]
                </a>
              ))}
              {sentence.unverified.length > 0 && (
                <span className="ml-1 rounded bg-amber-100 px-1 text-xs text-amber-900" title="A number not found in its sources">
                  check: {sentence.unverified.join(', ')}
                </span>
              )}{' '}
            </span>
          ))}
        </p>
      ) : (
        <div className={look.kind === 'failed' ? 'text-red-800' : 'text-slate-800'}>
          <p className="font-medium">{look.headline}</p>
          <p className="mt-1 text-slate-600">{look.detail}</p>
        </div>
      )}
      {look.kind === 'answer' && look.detail && <p className="mt-2 text-slate-600">{look.detail}</p>}

      {reply.sources.length > 0 && (
        <ol className="mt-3 space-y-1 border-t border-slate-100 pt-2 text-xs text-slate-600">
          {reply.sources.map((source) => (
            <li key={source.id} id={sourceId(source.id)} className="rounded px-1 transition-colors">
              [{source.id}]{' '}
              <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-blue-700 hover:underline">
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

function OfferBox({ offer, onResearch }: { offer: ResearchOffer; onResearch: (offer: ResearchOffer) => void }) {
  const text =
    offer.kind === 'new_topic'
      ? `This looks like a new topic (${offer.reason}).`
      : 'The saved research has no answer to this. The agent can research it on the web.'
  return (
    <div className="mt-3 rounded-md border border-blue-200 bg-blue-50 p-3">
      <p className="text-slate-700">{text}</p>
      <button
        onClick={() => onResearch(offer)}
        className="mt-2 rounded-md bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700"
      >
        Research “{offer.topic}”
      </button>
      <span className="ml-2 text-xs text-slate-500">
        {offer.questions} sub-questions × {offer.pages} pages · uses free quota
      </span>
    </div>
  )
}
