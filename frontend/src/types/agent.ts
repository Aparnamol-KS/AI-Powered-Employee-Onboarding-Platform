import type { KnowledgeSource } from './knowledge'

export interface AgentChatRequest {
  message: string
}

export interface AgentChatResponse {
  response: string
  sources?: KnowledgeSource[]
}
