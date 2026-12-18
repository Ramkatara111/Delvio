import { useState, type FormEvent } from 'react'
import { askQuestion, type AskReply, type ResearchOffer, type WaitInfo } from '../api'
import ChatReply from './ChatReply'
import WaitNotice from './WaitNotice'

/** One question and, once it arrives, its reply (or the error asking it). */
interface Message {
  id: string
  question: string
  reply?: AskReply
  error?: string
  wait?: WaitInfo // Gemini is busy: the agent waits before trying again (9c)
}

/** Ask questions about the saved research; follow-ups stay in one conversation (D-054, D-061). */
interface Props {
  onResearch?: (offer: ResearchOffer) => void
  hasResearch?: boolean // false: the knowledge base is empty, every answer would be "I don't know"
}

export default function ChatPage({ onResearch, hasResearch = true }: Props) {
  const [messages, setMessages] = useState<Message[]>([])
  const [question, setQuestion] = useState('')
  const [conversationId, setConversationId] = useState<string | undefined>()
  const waiting = messages.some((message) => !message.reply && !message.error)

  async function send(event: FormEvent) {
    event.preventDefault()
    const text = question.trim()
    if (text.length < 2 || waiting) return
    const id = `m${messages.length + 1}`
    setMessages((previous) => [...previous, { id, question: text }])
    setQuestion('')
    try {
      const reply = await askQuestion(text, conversationId, (wait) =>
        setMessages((previous) => previous.map((m) => (m.id === id ? { ...m, wait } : m))),
      )
      setConversationId(reply.conversation_id) // the server's ticket for follow-ups
      setMessages((previous) => previous.map((m) => (m.id === id ? { ...m, reply } : m)))
    } catch (problem) {
      const error = problem instanceof Error ? problem.message : String(problem)
      setMessages((previous) => previous.map((m) => (m.id === id ? { ...m, error } : m)))
    }
  }

  function newConversation() {
    setMessages([])
    setConversationId(undefined)
  }

  return (
    <div className="space-y-4">
      {messages.length === 0 && !hasResearch && (
        <p className="text-sm text-slate-500 dark:text-slate-400">
          There is no saved research to answer from yet. Research a topic first, or ask anyway: the agent will offer
          to research your question.
        </p>
      )}
      {messages.length === 0 && hasResearch && (
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Ask anything about the saved research, e.g. “Who founded DeepSeek?”, then follow up (“and where is it
          based?”). Answers use only the saved research, with a source for every sentence.
        </p>
      )}

      {messages.map((message) => (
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

      <form onSubmit={send} className="flex gap-2">
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={messages.length ? 'Ask a follow-up…' : 'Ask a question…'}
          maxLength={500}
          aria-label="Your question"
          className="min-w-0 flex-1 rounded-md border border-slate-300 dark:border-slate-600 px-3 py-2 focus:border-blue-500 dark:focus:border-blue-400 focus:outline-none"
        />
        <button
          type="submit"
          disabled={waiting || question.trim().length < 2}
          className="rounded-md bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300 dark:disabled:bg-slate-700"
        >
          Ask
        </button>
        {messages.length > 0 && (
          <button type="button" onClick={newConversation} className="rounded-md border border-slate-300 dark:border-slate-600 px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-slate-800/50">
            New conversation
          </button>
        )}
      </form>
    </div>
  )
}
