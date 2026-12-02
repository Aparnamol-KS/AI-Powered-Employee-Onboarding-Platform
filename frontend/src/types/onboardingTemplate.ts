export interface OnboardingTemplateTask {
  id: number
  title: string
  description: string
  position: number
  depends_on_task_id: number | null
}

export interface OnboardingTemplate {
  id: number
  code: string
  name: string
  department: string
  role: string
  description: string
  is_active: boolean
}

export interface OnboardingTemplateDetail extends OnboardingTemplate {
  tasks: OnboardingTemplateTask[]
}
