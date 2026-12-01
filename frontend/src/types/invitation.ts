export type InvitationRole = 'employee' | 'manager'

export interface Invitation {
  id: number
  email: string
  role: InvitationRole
  employee_id: number | null
  created_at: string
  expires_at: string
  used_at: string | null
  revoked_at: string | null
}

export interface InvitationCreateRequest {
  email: string
  role: InvitationRole
  employee_id?: number | null
}

export interface InvitationCreateResponse extends Invitation {
  token: string
}

export interface InvitationInspectResponse {
  valid: boolean
}

export interface InvitationActivateRequest {
  token: string
  password: string
}

export interface InvitationActivationResponse {
  message: string
}
