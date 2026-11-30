type ChatInputProps = {
  onSubmit: (question: string) => void
  disabled: boolean
}

import { useState, type FormEvent, type KeyboardEvent } from 'react'

export function ChatInput({ onSubmit, disabled }: ChatInputProps) {
  const [question, setQuestion] = useState('')
  const canSubmit = question.trim().length > 0 && !disabled

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canSubmit) return
    onSubmit(question.trim())
    setQuestion('')
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <form onSubmit={submit} className="mt-2 shrink-0 rounded-3xl border border-[#3A3F4A] bg-[#252933] p-1.5 transition focus-within:border-indigo-400/60 focus-within:ring-2 focus-within:ring-indigo-400/15">
      <label htmlFor="question" className="sr-only">Ask a question about company documents</label>
      <div className="flex items-end gap-2">
        <textarea
          id="question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          rows={1}
          placeholder="Ask about company policies or processes…"
          className="max-h-28 min-h-10 min-w-0 flex-1 resize-none overflow-y-auto bg-transparent px-3 py-2 text-sm leading-6 text-[#F1F3F8] outline-none placeholder:text-[#858C9A] focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        />
        <button type="submit" aria-label={disabled ? 'Sending question' : 'Send question'} disabled={!canSubmit} className="mb-0.5 inline-grid size-9 shrink-0 place-items-center rounded-full bg-indigo-500 text-white transition hover:bg-indigo-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 disabled:cursor-not-allowed disabled:bg-[#3A3F4A] disabled:text-[#858C9A]">
          <svg viewBox="0 0 20 20" fill="currentColor" className="size-4" aria-hidden="true"><path d="M2.7 2.2a.75.75 0 0 0-.95.92l1.35 4.72a.75.75 0 0 0 .62.53l6.42.92-6.42.92a.75.75 0 0 0-.62.53l-1.35 4.72a.75.75 0 0 0 1.06.87l14-7a.75.75 0 0 0 0-1.34l-14-7Z" /></svg>
        </button>
      </div>
    </form>
  )
}
