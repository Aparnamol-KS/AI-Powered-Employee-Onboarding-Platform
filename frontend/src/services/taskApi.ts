import apiClient from './apiClient'
import type { NextTaskResponse, Task } from '../types/onboardingPlan'

export async function getNextTask(planId: number): Promise<NextTaskResponse> {
  const response = await apiClient.get<unknown>(`/plans/${planId}/tasks/next`)
  const data = response.data

  if (
    typeof data !== 'object'
    || data === null
    || !('task' in data)
    || !(data.task === null || typeof data.task === 'object')
  ) {
    throw new Error('The next-task service returned an invalid response.')
  }

  return data as NextTaskResponse
}

export async function completeTask(taskId: number): Promise<Task> {
  const response = await apiClient.post<Task>(`/tasks/${taskId}/complete`)
  return response.data
}
