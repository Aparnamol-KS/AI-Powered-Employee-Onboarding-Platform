import apiClient from './apiClient'
import type { OnboardingPlan, OnboardingPlanDetail } from '../types/onboardingPlan'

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
