import type { KnowledgeResponse } from '../../types/knowledge'
import { SourceList } from './SourceList'

export type ConversationMessage =
  | { id: string; role: 'user'; text: string }
  | { id: string; role: 'assistant'; response: KnowledgeResponse }
  | { id: string; role: 'loading' }

type ChatMessageProps = {
  message: ConversationMessage
}

export function ChatMessage({ message }: ChatMessageProps) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end">
      <div className="max-w-[85%] break-words rounded-3xl bg-[#252933] px-4 py-2.5 text-sm leading-6 text-[#F1F3F8] [overflow-wrap:anywhere] sm:max-w-[75%]">
          {message.text}
        </div>
      </div>
    )
  }

  if (message.role === 'loading') {
    return (
      <div className="flex items-start gap-3" role="status" aria-label="Assistant is preparing an answer">
        <div className="flex items-center gap-2 py-2 text-sm text-[#A7ADBB]">
          <span className="size-2 animate-pulse rounded-full bg-indigo-300" />
          Searching company documents…
        </div>
      </div>
    )
  }

  const isInsufficient = message.response.status === 'insufficient_context'

  return (
    <div className="flex items-start gap-3">
      <article className="min-w-0 max-w-full break-words py-1 text-[15px] leading-7 text-[#E2E5EC] [overflow-wrap:anywhere]">
        {isInsufficient && <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-amber-300">Not enough information in the documents</p>}
        <p className="whitespace-pre-wrap">{message.response.answer}</p>
        <SourceList sources={message.response.sources} />
      </article>
    </div>
  )
}
