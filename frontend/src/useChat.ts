// A React "hook": the Ask conversation (D-054, D-061), kept in App so the start
// screen's input box can send the first question and the chat page shows the rest.
import { useState } from 'react'
import { askQuestion, type AskReply, type WaitInfo } from './api'

/** One question and, once it arrives, its reply (or the error asking it). */
export interface ChatMessage {
  id: string
  question: string
  reply?: AskReply
  error?: string
  wait?: WaitInfo // Gemini is busy: the agent waits before trying again (9c)
}

export interface ChatState {
  messages: ChatMessage[]
  waiting: boolean // a question is still being answered
  send: (question: string) => Promise<void>
  reset: () => void // a new conversation
}

/** Ask questions about the saved research; follow-ups stay in one conversation. */
export function useChat(): ChatState {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [conversationId, setConversationId] = useState<string | undefined>()
  const waiting = messages.some((message) => !message.reply && !message.error)

  async function send(question: string) {
    const text = question.trim()
    if (text.length < 2 || waiting) return
    const id = `m${messages.length + 1}`
    const update = (change: Partial<ChatMessage>) =>
      setMessages((previous) => previous.map((m) => (m.id === id ? { ...m, ...change } : m)))
    setMessages((previous) => [...previous, { id, question: text }])
    try {
      const reply = await askQuestion(text, conversationId, (wait) => update({ wait }))
      setConversationId(reply.conversation_id) // the server's ticket for follow-ups
      update({ reply })
    } catch (problem) {
      update({ error: problem instanceof Error ? problem.message : String(problem) })
    }
  }

  function reset() {
    setMessages([])
    setConversationId(undefined)
  }

  return { messages, waiting, send, reset }
}
