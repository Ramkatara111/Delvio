// A React "hook": the Ask conversation (D-054, D-061), kept in App so the start
// screen's input box can send the first question and the chat page shows the rest.
import { useState } from 'react'
import { askAboutImage, askQuestion, type AskReply, type ImageReply, type WaitInfo } from './api'
import { DEFAULT_IMAGE_QUESTION, readAsBase64 } from './image'

/** One question and, once it arrives, its reply (or the error asking it). */
export interface ChatMessage {
  id: string
  question: string
  reply?: AskReply
  image?: string // a photo sent with the question: a short-lived preview address in this tab (9f)
  imageReply?: ImageReply // the answer about that photo
  error?: string
  wait?: WaitInfo // Gemini is busy: the agent waits before trying again (9c)
}

export interface ChatState {
  messages: ChatMessage[]
  waiting: boolean // a question is still being answered
  send: (question: string, image?: File) => Promise<void>
  reset: () => void // a new conversation
}

/** Ask questions about the saved research; follow-ups stay in one conversation. */
export function useChat(): ChatState {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [conversationId, setConversationId] = useState<string | undefined>()
  const waiting = messages.some((message) => !message.reply && !message.imageReply && !message.error)

  async function send(question: string, image?: File) {
    const text = question.trim() || (image ? DEFAULT_IMAGE_QUESTION : '')
    if (text.length < 2 || waiting) return
    const id = `m${messages.length + 1}`
    const update = (change: Partial<ChatMessage>) =>
      setMessages((previous) => previous.map((m) => (m.id === id ? { ...m, ...change } : m)))
    // The photo stays in this tab only (an "object URL"), for the small preview in the chat.
    setMessages((previous) => [...previous, { id, question: text, image: image && URL.createObjectURL(image) }])
    if (image) {
      // A photo question stands alone: it isn't part of the conversation's follow-ups (D-093).
      try {
        update({ imageReply: await askAboutImage(text, await readAsBase64(image), (wait) => update({ wait })) })
      } catch (problem) {
        update({ error: problem instanceof Error ? problem.message : String(problem) })
      }
      return
    }
    try {
      const reply = await askQuestion(text, conversationId, (wait) => update({ wait }))
      setConversationId(reply.conversation_id) // the server's ticket for follow-ups
      update({ reply })
    } catch (problem) {
      update({ error: problem instanceof Error ? problem.message : String(problem) })
    }
  }

  function reset() {
    for (const message of messages) if (message.image) URL.revokeObjectURL(message.image) // let the browser forget the photos
    setMessages([])
    setConversationId(undefined)
  }

  return { messages, waiting, send, reset }
}
