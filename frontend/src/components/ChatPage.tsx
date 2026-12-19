import { useState, type FormEvent } from 'react'
import type { ResearchOffer } from '../api'
import type { ChatState } from '../useChat'
import ChatReply from './ChatReply'
import WaitNotice from './WaitNotice'

/** The Ask conversation (D-054, D-061): its state lives in App (`useChat`), so the
 *  start screen's input box can send the first question. */
interface Props {
  chat: ChatState
  onResearch?: (offer: ResearchOffer) => void
}

export default function ChatPage({ chat, onResearch }: Props) {
  const [question, setQuestion] = useState('')

  function send(event: FormEvent) {
    event.preventDefault()
    if (question.trim().length < 2 || chat.waiting) return
    void chat.send(question)
    setQuestion('')
  }

  return (
    <div className="space-y-4">
      {chat.messages.map((message) => (
        <div key={message.id} className="space-y-2">
          <p className="ml-auto w-fit max-w-[80%] rounded-lg bg-blue-600 px-3 py-2 text-sm text-white">{message.question}</p>
          {message.reply && <ChatReply reply={message.reply} messageId={message.id} onResearch={onResearch} />}
          {message.error && (
            <p className="rounded-md border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 px-3 py-2 text-sm text-red-800 dark:text-red-300">{message.error}</p>
          )}
          {!message.reply && !message.error && message.wait && <WaitNotice wait={message.wait} />}
          {!message.reply && !message.error && !message.wait && (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Searching the saved research and answering… (the first question after starting the server can take up to a minute while the search model loads)
            </p>
          )}
        </div>
      ))}

      {/* Follow-ups. The next task moves this to the big input box at the bottom of the page. */}
      <form onSubmit={send} className="flex gap-2">
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Ask a follow-up…"
          maxLength={500}
          aria-label="Your question"
          className="min-w-0 flex-1 rounded-md border border-slate-300 dark:border-slate-600 px-3 py-2 focus:border-blue-500 dark:focus:border-blue-400 focus:outline-none"
        />
        <button
          type="submit"
          disabled={chat.waiting || question.trim().length < 2}
          className="rounded-md bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300 dark:disabled:bg-slate-700"
        >
          Ask
        </button>
      </form>
    </div>
  )
}
