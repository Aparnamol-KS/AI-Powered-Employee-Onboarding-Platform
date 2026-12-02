import apiClient from './apiClient'
import type { OnboardingTemplate, OnboardingTemplateDetail } from '../types/onboardingTemplate'

export async function getOnboardingTemplates(): Promise<OnboardingTemplate[]> {
  const response = await apiClient.get<OnboardingTemplate[]>('/onboarding-templates')
  if (!Array.isArray(response.data)) {
    throw new Error('The onboarding-template service returned an invalid response.')
  }
  return response.data
}

export async function getOnboardingTemplate(templateId: number): Promise<OnboardingTemplateDetail> {
  const response = await apiClient.get<OnboardingTemplateDetail>(`/onboarding-templates/${templateId}`)
  return response.data
}
