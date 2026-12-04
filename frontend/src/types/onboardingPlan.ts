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

export type NextTaskResponse = {
  task: Task | null
}
