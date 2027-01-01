import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { SourceList } from '../knowledge/SourceList'
import type { KnowledgeSource } from '../../types/knowledge'
import { MarkdownResponse } from './MarkdownResponse'
import { sendAgentMessage } from '../../services/agentApi'
import { getApiErrorMessage } from '../../utils/apiErrors'

type ChatEntry = {
  id: string
  role: 'employee' | 'assistant'
  text: string
  sources?: KnowledgeSource[]
}

export default function EmployeeAgentChat() {
  const [messages, setMessages] = useState<ChatEntry[]>([])
  const [draft, setDraft] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<{ message: string; prompt: string } | null>(null)
  const conversationRef = useRef<HTMLDivElement>(null)
  const inProgress = useRef(false)

  useEffect(() => {
    const conversation = conversationRef.current
    conversation?.scrollTo({ top: conversation.scrollHeight, behavior: 'smooth' })
  }, [messages, loading, error])

  async function sendMessage(value: string, addEmployeeMessage = true) {
    const message = value.trim()
    if (!message || inProgress.current) return

    inProgress.current = true
    setLoading(true)
    setError(null)
    if (addEmployeeMessage) {
      setMessages((current) => [...current, { id: crypto.randomUUID(), role: 'employee', text: message }])
    }

    try {
      const result = await sendAgentMessage(message)
      setMessages((current) => [...current, { id: crypto.randomUUID(), role: 'assistant', text: result.response, sources: result.sources }])
    } catch (requestError) {
      setError({
        message: getApiErrorMessage(requestError, 'The AI Coworker could not complete that request. Please try again.'),
        prompt: message,
      })
    } finally {
      inProgress.current = false
      setLoading(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft.trim() || loading) return
    const submitted = draft
    setDraft('')
    void sendMessage(submitted)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <section className="flex h-[calc(100dvh-8rem)] min-h-80 min-w-0 flex-col overflow-hidden rounded-2xl border border-[#353943] bg-[#20232B] lg:h-[calc(100dvh-4rem)]" aria-label="AI Coworker chat">
      <header className="shrink-0 border-b border-[#353943] px-4 py-3">
        <h1 className="text-xl font-semibold text-[#F1F3F8]">AI Coworker</h1>
        <p className="mt-0.5 text-sm text-[#A7ADBB]">Get guidance on onboarding tasks and company procedures.</p>
      </header>

      <div ref={conversationRef} className="scrollbar-hidden min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-4 py-4" aria-label="Conversation" aria-live="polite">
        {messages.length === 0 && (
          <p className="mx-auto max-w-xs py-8 text-center text-sm leading-6 text-[#A7ADBB]">
            Try “How do I set up Python for work?” or “What’s my next onboarding task?”
          </p>
        )}
        {messages.map((message) => message.role === 'employee' ? (
          <div key={message.id} className="flex justify-end">
            <p className="max-w-[88%] whitespace-pre-wrap break-words rounded-2xl bg-[#303541] px-3.5 py-2.5 text-sm leading-6 text-[#F1F3F8] [overflow-wrap:anywhere]">{message.text}</p>
          </div>
        ) : (
          <div key={message.id} className="min-w-0">
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-indigo-300">AI Coworker</p>
            <MarkdownResponse content={message.text} />
            {message.sources && <SourceList sources={message.sources} />}
          </div>
        ))}
        {loading && (
          <div role="status" aria-label="AI Coworker is responding" className="flex items-center gap-2 text-sm text-[#A7ADBB]">
            <span className="flex gap-1" aria-hidden="true"><i className="size-1.5 animate-pulse rounded-full bg-indigo-300" /><i className="size-1.5 animate-pulse rounded-full bg-indigo-300 [animation-delay:150ms]" /><i className="size-1.5 animate-pulse rounded-full bg-indigo-300 [animation-delay:300ms]" /></span>
            OnboardIQ is responding...
          </div>
        )}
        {error && (
          <div role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">
            <p>{error.message}</p>
            <button type="button" onClick={() => void sendMessage(error.prompt, false)} disabled={loading} className="mt-2 font-medium underline underline-offset-2 disabled:opacity-60">Retry</button>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="shrink-0 border-t border-[#353943] p-3">
        <label htmlFor="agent-message" className="sr-only">Message the AI Coworker</label>
        <div className="flex items-end gap-2 rounded-xl border border-[#3A3F4A] bg-[#17191F] p-1.5 focus-within:border-indigo-400/60">
          <textarea
            id="agent-message"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            maxLength={4000}
            disabled={loading}
            placeholder="Message your AI Coworker..."
            className="max-h-28 min-h-10 min-w-0 flex-1 resize-y bg-transparent px-2.5 py-2 text-sm leading-5 text-white outline-none placeholder:text-[#858C9A] disabled:opacity-60"
          />
          <button type="submit" disabled={loading || !draft.trim()} className="mb-0.5 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-400 disabled:cursor-not-allowed disabled:bg-[#353943] disabled:text-[#858C9A]">
            {loading ? '...' : 'Send'}
          </button>
        </div>
        <p className="mt-1.5 text-[11px] text-[#858C9A]">Enter to send - Shift+Enter for a new line</p>
      </form>
    </section>
  )
}
