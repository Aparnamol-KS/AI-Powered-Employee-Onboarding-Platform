export type EmployeeAccountStatus = 'activated' | 'invitation_pending' | 'no_account'

export type Employee = {
  id: number
  name: string
  email: string
  department: string
  role: string
  is_active: boolean
  created_at: string
  account_status?: EmployeeAccountStatus
  invitation_eligible?: boolean
}

export type EmployeeCreateRequest = {
  name: string
  email: string
  department: string
  role: string
}

export type EmployeeUpdateRequest = Partial<EmployeeCreateRequest>
