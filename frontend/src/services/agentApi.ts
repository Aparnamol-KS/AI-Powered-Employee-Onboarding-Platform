import apiClient from './apiClient'
import type { AgentChatRequest, AgentChatResponse } from '../types/agent'

export async function sendAgentMessage(message: string): Promise<AgentChatResponse> {
  const request: AgentChatRequest = { message }
  const response = await apiClient.post<AgentChatResponse>('/agent/chat', request)
  return response.data
}
