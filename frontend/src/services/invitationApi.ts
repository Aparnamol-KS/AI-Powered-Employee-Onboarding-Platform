import apiClient from './apiClient'
import type {
  Invitation,
  InvitationActivationResponse,
  InvitationActivateRequest,
  InvitationCreateRequest,
  InvitationCreateResponse,
  InvitationInspectResponse,
} from '../types/invitation'

export async function createInvitation(
  request: InvitationCreateRequest,
): Promise<InvitationCreateResponse> {
  const response = await apiClient.post<InvitationCreateResponse>('/invitations', request)
  return response.data
}

export async function getPendingInvitations(): Promise<Invitation[]> {
  const response = await apiClient.get<Invitation[]>('/invitations')
  if (!Array.isArray(response.data)) {
    throw new Error('The invitation service returned an invalid response.')
  }
  return response.data
}

export async function revokeInvitation(invitationId: number): Promise<Invitation> {
  const response = await apiClient.post<Invitation>(`/invitations/${invitationId}/revoke`)
  return response.data
}

export async function inspectInvitation(token: string): Promise<InvitationInspectResponse> {
  const response = await apiClient.post<InvitationInspectResponse>('/invitations/inspect', { token })
  return response.data
}

export async function activateInvitation(
  request: InvitationActivateRequest,
): Promise<InvitationActivationResponse> {
  const response = await apiClient.post<InvitationActivationResponse>('/invitations/activate', request)
  return response.data
}
