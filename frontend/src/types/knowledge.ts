export type KnowledgeRequest = {
  question: string
}

export type KnowledgeSource = {
  document_name: string
  page_number: number | null
  chunk_index: number
}

export type KnowledgeResponse = {
  answer: string
  status: "answered" | "insufficient_context"
  sources: KnowledgeSource[]
}
