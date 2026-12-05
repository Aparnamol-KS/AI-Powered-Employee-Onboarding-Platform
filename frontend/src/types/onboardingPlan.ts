export type Task = {
  id: number
  plan_id: number
  title: string
  description: string | null
  position: number
  status: 'pending' | 'completed'
  depends_on_task_id: number | null
  completed_at: string | null
}

export type OnboardingPlan = {
  id: number
  employee_id: number
  template_id?: number | null
  title: string
  created_at: string
}

export type OnboardingPlanDetail = OnboardingPlan & {
  tasks: Task[]
}

export type AIGeneratedPlanTaskDraft = {
  key: string
  title: string
  description: string
  position: number
  depends_on: string | null
}

export type AIGeneratedPlanSource = {
  source_id: string
  document_name: string
  page_number: number | null
  chunk_index: number
  score: number
}

export type AIGeneratedPlanDraft = {
  title: string
  tasks: AIGeneratedPlanTaskDraft[]
  sources: AIGeneratedPlanSource[]
}

export type ApproveAIGeneratedPlanDraftRequest = {
  approval_id: string
  title: string
  tasks: AIGeneratedPlanTaskDraft[]
}

export type NextTaskResponse = {
  task: Task | null
}
