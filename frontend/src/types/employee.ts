export type EmployeeAccountStatus = 'activated' | 'invitation_pending' | 'no_account'

export type Employee = {
  id: number
  name: string
  email: string
  department: string
  role: string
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
  template_id?: number | null
}

export type EmployeeUpdateRequest = Partial<EmployeeCreateRequest>
