import { useEffect, useRef, type ComponentProps } from 'react'
import type { ResearchOffer } from '../api'
import type { ChatState } from '../useChat'
import ChatReply from './ChatReply'
import ImageReplyView from './ImageReplyView'
import Composer from './Composer'
import WaitNotice from './WaitNotice'

/** The Ask conversation (D-054, D-061), like a chat app (9e): the messages, and the
 *  big input box stuck to the bottom of the page. Its state lives in App (`useChat`). */
interface Props {
  chat: ChatState
  onResearch?: (offer: ResearchOffer) => void
  composer: Omit<ComponentProps<typeof Composer>, 'placeholder'> // the box's switch and send handlers
}

export default function ChatPage({ chat, onResearch, composer }: Props) {
  // Each new question or answer scrolls into view, like a chat app.
  const end = useRef<HTMLDivElement>(null)
  const last = chat.messages[chat.messages.length - 1]
  const lastState = last ? `${last.id}:${last.reply || last.imageReply ? 'reply' : last.error ? 'error' : last.wait ? 'wait' : 'asked'}` : ''
  useEffect(() => {
    // To the very bottom of the page, not just "into view": a short last message can be inside
    // the window yet hidden behind the sticky input box, and then scrollIntoView doesn't move (C-038).
    if (!end.current) return
    window.scrollTo?.({ top: document.documentElement.scrollHeight, behavior: 'smooth' })
  }, [lastState])

  return (
    <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-3xl flex-col">
      <div className="mb-4 flex justify-end">
        <button
          type="button"
          onClick={chat.reset}
          disabled={chat.waiting}
          className="rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-600 dark:hover:bg-slate-800"
        >
          New conversation
        </button>
      </div>

      <div className="flex-1 space-y-6">
        {chat.messages.map((message) => (
          <div key={message.id} className="space-y-2">
            {message.image && (
              <img src={message.image} alt="The photo you asked about" className="ml-auto block h-32 max-w-[60%] rounded-2xl object-cover" />
            )}
            <p className="ml-auto w-fit max-w-[80%] whitespace-pre-wrap rounded-2xl bg-blue-600 px-4 py-2 text-sm text-white">{message.question}</p>
            {message.reply && <ChatReply reply={message.reply} messageId={message.id} onResearch={onResearch} />}
            {message.imageReply && <ImageReplyView reply={message.imageReply} onResearch={onResearch} />}
            {message.error && (
              <p className="rounded-md border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 px-3 py-2 text-sm text-red-800 dark:text-red-300">{message.error}</p>
            )}
            {!message.reply && !message.imageReply && !message.error && message.wait && <WaitNotice wait={message.wait} />}
            {!message.reply && !message.imageReply && !message.error && !message.wait && message.image && (
              <p className="text-sm text-slate-500 dark:text-slate-400">Gemini is looking at the photo…</p>
            )}
            {!message.reply && !message.imageReply && !message.error && !message.wait && !message.image && (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Searching the saved research and answering… (the first question after starting the server can take up to a minute while the search model loads)
              </p>
            )}
          </div>
        ))}
        <div ref={end} />
      </div>

      {/* The input box stays at the bottom of the window while the messages scroll. */}
      <div className="sticky bottom-0 mt-6 bg-slate-50 pt-2 pb-4 dark:bg-slate-950">
        <Composer {...composer} placeholder="Ask a follow-up…" />
      </div>
    </div>
  )
}
