import axios from 'axios'
import type { KnowledgeRequest, KnowledgeResponse } from '../types/knowledge'

const api = axios.create({
  baseURL: '/',
  headers: {
    'Content-Type': 'application/json',
  },
})

export async function askKnowledge(question: string): Promise<KnowledgeResponse> {
  const request: KnowledgeRequest = { question }
  const response = await api.post<KnowledgeResponse>('/knowledge/ask', request)
  return response.data
}
