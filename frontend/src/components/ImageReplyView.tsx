import type { ImageReply, ResearchOffer } from '../api'
import { OfferBox } from './ChatReply'

/** The answer about a photo (9f, D-093): from the picture itself, so it has no web sources, and says so. */
export default function ImageReplyView({ reply, onResearch }: { reply: ImageReply; onResearch?: (offer: ResearchOffer) => void }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm dark:border-slate-700 dark:bg-slate-900">
      {reply.answered ? (
        <>
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">From the image · no web sources</p>
          <p className="whitespace-pre-line leading-relaxed text-slate-800 dark:text-slate-200">{reply.answer}</p>
        </>
      ) : (
        <div className="text-red-800 dark:text-red-300">
          <p className="font-medium">Could not answer right now</p>
          <p className="mt-1 text-slate-600 dark:text-slate-400">Gemini is busy or today's free quota is used up. Try again later.</p>
        </div>
      )}
      {reply.offer && onResearch && <OfferBox offer={reply.offer} onResearch={onResearch} />}
    </div>
  )
}
