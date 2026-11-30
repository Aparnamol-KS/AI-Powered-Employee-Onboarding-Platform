import type { KnowledgeSource } from '../../types/knowledge'

type SourceListProps = {
  sources: KnowledgeSource[]
}

export function SourceList({ sources }: SourceListProps) {
  if (sources.length === 0) return null

  return (
    <div className="mt-4 border-t border-[#3A3F4A] pt-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-[#A7ADBB]">Sources</h3>
      <ul className="mt-2 space-y-2">
        {sources.map((source, index) => (
          <li key={`${source.document_name}-${source.page_number}-${source.chunk_index}-${index}`} className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 break-words text-xs text-[#A7ADBB] [overflow-wrap:anywhere]">
            <span className="font-medium text-[#D4D8E1]">{source.document_name}</span>
            {source.page_number !== null && <span>Page {source.page_number}</span>}
          </li>
        ))}
      </ul>
    </div>
  )
}
