export type EmployeeAccountStatus = 'activated' | 'invitation_pending' | 'no_account'
export const EXPERIENCE_LEVELS = [
  'Fresher',
  '0-1 years',
  '1-3 years',
  '3-5 years',
  '5+ years',
] as const
export type ExperienceLevel = (typeof EXPERIENCE_LEVELS)[number]

export type Employee = {
  id: number
  name: string
  email: string
  department: string
  role: string
  experience_level?: ExperienceLevel | null
  previous_experience?: string | null
  technical_skills?: string[] | null
  technology_stack?: string[] | null
  joining_date?: string | null
  is_active: boolean
  created_at: string
  template_id?: number | null
  onboarding_template?: { id: number; name: string } | null
  account_status?: EmployeeAccountStatus
  invitation_eligible?: boolean
}

export type EmployeeCreateRequest = {
  name: string
  email: string
  department: string
  role: string
  experience_level: ExperienceLevel
  previous_experience?: string | null
  technical_skills?: string[] | null
  technology_stack?: string[] | null
  joining_date?: string | null
  template_id?: number | null
}

export type EmployeeUpdateRequest = Partial<Omit<EmployeeCreateRequest, 'experience_level'>> & {
  experience_level?: ExperienceLevel | null
}
