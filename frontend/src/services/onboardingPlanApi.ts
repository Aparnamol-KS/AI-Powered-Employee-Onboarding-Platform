import apiClient from './apiClient'
import type {
  AIGeneratedPlanDraft,
  ApproveAIGeneratedPlanDraftRequest,
  OnboardingPlan,
  OnboardingPlanDetail,
} from '../types/onboardingPlan'

export async function getEmployeePlans(employeeId: number): Promise<OnboardingPlan[]> {
  const response = await apiClient.get<OnboardingPlan[]>(`/employees/${employeeId}/plans`)
  return response.data
}

export async function getPlanDetails(planId: number): Promise<OnboardingPlanDetail> {
  const response = await apiClient.get<unknown>(`/plans/${planId}`)
  const data = response.data

  if (
    typeof data !== 'object'
    || data === null
    || !('tasks' in data)
    || !Array.isArray(data.tasks)
  ) {
    throw new Error('The onboarding plan service returned invalid plan details.')
  }

  return data as OnboardingPlanDetail
}

export async function generateEmployeePlan(
  employeeId: number,
): Promise<OnboardingPlanDetail> {
  const response = await apiClient.post<unknown>(
    `/employees/${employeeId}/plans/generate`,
  )
  const data = response.data

  if (
    typeof data !== 'object'
    || data === null
    || !('id' in data)
    || !('employee_id' in data)
    || !('title' in data)
    || !('created_at' in data)
    || !('tasks' in data)
    || !Array.isArray(data.tasks)
  ) {
    throw new Error('The plan-generation service returned invalid plan details.')
  }

  return data as OnboardingPlanDetail
}

export async function generateAIPlanDraft(
  employeeId: number,
): Promise<AIGeneratedPlanDraft> {
  const response = await apiClient.post<unknown>(
    `/employees/${employeeId}/plans/ai-draft`,
  )
  const data = response.data
  if (
    typeof data !== 'object'
    || data === null
    || !('title' in data)
    || typeof data.title !== 'string'
    || !('tasks' in data)
    || !Array.isArray(data.tasks)
    || !('sources' in data)
    || !Array.isArray(data.sources)
  ) {
    throw new Error('The AI plan service returned an invalid draft.')
  }
  return data as AIGeneratedPlanDraft
}

export async function approveAIPlanDraft(
  employeeId: number,
  draft: ApproveAIGeneratedPlanDraftRequest,
): Promise<OnboardingPlanDetail> {
  const response = await apiClient.post<unknown>(
    `/employees/${employeeId}/plans/ai-draft/approve`,
    draft,
  )
  const data = response.data
  if (
    typeof data !== 'object'
    || data === null
    || !('id' in data)
    || !('employee_id' in data)
    || data.employee_id !== employeeId
    || !('title' in data)
    || typeof data.title !== 'string'
    || !('created_at' in data)
    || !('tasks' in data)
    || !Array.isArray(data.tasks)
  ) {
    throw new Error('The plan approval service returned invalid plan details.')
  }
  return data as OnboardingPlanDetail
}
