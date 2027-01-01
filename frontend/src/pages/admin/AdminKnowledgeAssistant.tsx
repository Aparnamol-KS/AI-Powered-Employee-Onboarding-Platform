import { useEffect, useRef, useState } from 'react'
import { ChatInput } from '../../components/knowledge/ChatInput'
import { ChatMessage, type ConversationMessage } from '../../components/knowledge/ChatMessage'
import { askKnowledge } from '../../services/knowledgeApi'

function getFriendlyError(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const status = (error as { response?: { status?: number } }).response?.status
    if (status === 502) return 'The assistant could not prepare an answer just now. Please try again.'
    if (status === 503) return 'The knowledge service is temporarily unavailable. Please try again shortly.'
  }

  return 'We could not reach the Knowledge Assistant. Check your connection and try again.'
}

export default function AdminKnowledgeAssistant({ active }: { active: boolean }) {
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<{ question: string; message: string } | null>(null)
  const requestInProgress = useRef(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!active) return
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [active, messages, isLoading, error])

  async function submitQuestion(question: string, addUserMessage = true) {
    const trimmedQuestion = question.trim()
    if (!trimmedQuestion || requestInProgress.current) return

    requestInProgress.current = true
    setIsLoading(true)
    setError(null)
    if (addUserMessage) {
      setMessages((current) => [...current, { id: crypto.randomUUID(), role: 'user', text: trimmedQuestion }])
    }

    try {
      const response = await askKnowledge(trimmedQuestion)
      setMessages((current) => [...current, { id: crypto.randomUUID(), role: 'assistant', response }])
    } catch (requestError) {
      setError({ question: trimmedQuestion, message: getFriendlyError(requestError) })
    } finally {
      requestInProgress.current = false
      setIsLoading(false)
    }
  }

  if (!active) return null

  return (
    <section className="mx-auto flex h-full min-h-0 w-full max-w-3xl flex-col">
      <section aria-label="Conversation" aria-live="polite" className="scrollbar-hidden min-h-0 flex-1 space-y-7 overflow-y-auto overscroll-contain px-1 py-4 sm:px-3">
        {messages.length === 0 && (
          <div className="flex min-h-full flex-col items-center justify-center px-4 text-center">
            <div className="mb-4 grid size-12 place-items-center rounded-full bg-indigo-400/10 text-indigo-300" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" className="size-6"><path strokeLinecap="round" strokeLinejoin="round" d="M8 10h8M8 14h5m-9 6 1.8-3.6A8 8 0 1 1 20 14.5L21 20l-5.4-1.3A8 8 0 0 1 4 12c0-.7.1-1.4.3-2" /></svg>
            </div>
            <p className="max-w-md text-sm leading-6 text-[#A7ADBB]">Ask about the Git workflow, code reviews, or setting up your development environment.</p>
          </div>
        )}

        {messages.map((message) => <ChatMessage key={message.id} message={message} />)}
        {isLoading && <ChatMessage message={{ id: 'loading', role: 'loading' }} />}
        {error && (
          <div role="alert" className="ml-auto max-w-xl break-words rounded-2xl border border-rose-400/30 bg-rose-950/40 p-4 text-sm leading-6 text-rose-200 [overflow-wrap:anywhere]">
            <p>{error.message}</p>
            <button type="button" onClick={() => void submitQuestion(error.question, false)} disabled={isLoading} className="mt-3 font-semibold underline underline-offset-2 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-200 disabled:opacity-60">
              Try again
            </button>
          </div>
        )}
        <div ref={bottomRef} />
      </section>

      <ChatInput onSubmit={(question) => void submitQuestion(question)} disabled={isLoading} />
    </section>
  )
}
