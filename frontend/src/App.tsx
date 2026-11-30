import { useEffect, useRef, useState } from 'react'
import { ChatInput } from './components/knowledge/ChatInput'
import { ChatMessage, type ConversationMessage } from './components/knowledge/ChatMessage'
import { askKnowledge } from './services/knowledgeApi'
import './App.css'

function getFriendlyError(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const status = (error as { response?: { status?: number } }).response?.status
    if (status === 502) return 'The assistant could not prepare an answer just now. Please try again.'
    if (status === 503) return 'The knowledge service is temporarily unavailable. Please try again shortly.'
  }

  return 'We could not reach the Knowledge Assistant. Check your connection and try again.'
}

function App() {
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<{ question: string; message: string } | null>(null)
  const requestInProgress = useRef(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, isLoading, error])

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

  return (
    <div className="app-shell flex flex-col overflow-hidden bg-[#17191F] text-[#F1F3F8]">
      <header className="shrink-0 border-b border-[#353943] bg-[#20232B]">
        <div className="mx-auto flex w-full max-w-5xl items-center justify-between  px-4 py-2 sm:px-6">
          <a href="#top" className="flex items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-indigo-400">
            <span className="grid size-8 place-items-center rounded-lg bg-indigo-500 text-base font-bold text-white" aria-hidden="true">O</span>
            <span className="text-base font-semibold tracking-tight">OnboardIQ</span>
          </a>
          <span className="hidden text-sm text-[#A7ADBB] sm:inline">Your onboarding companion</span>
        </div>
      </header>

      <main id="top" className="mx-auto flex min-h-0 w-full max-w-5xl flex-1 flex-col px-4 py-3 sm:px-6 sm:py-4">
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
      </main>
    </div>
  )
}

export default App
