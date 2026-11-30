import apiClient from './apiClient'
import type { KnowledgeRequest, KnowledgeResponse } from '../types/knowledge'

export async function askKnowledge(question: string): Promise<KnowledgeResponse> {
  const request: KnowledgeRequest = { question }
  const response = await apiClient.post<KnowledgeResponse>('/knowledge/ask', request)
  return response.data
}
