
import apiClient from './apiClient'

export type UserRole = 'employee' | 'manager' | 'admin'

export interface CurrentUser {
    id: number
    email: string
    role: UserRole
    employee_id: number | null
}

interface AuthActionResponse {
    message: string
}

export interface LoginCredentials {
    email: string
    password: string
}

export async function login(credentials: LoginCredentials) {
    const response = await apiClient.post<AuthActionResponse>(
        '/auth/login',
        credentials,
    )

    return response.data
}

export async function getCurrentUser() {
    const response = await apiClient.get<CurrentUser>('/auth/me')

    return response.data
}

export async function logout() {
    const response = await apiClient.post<AuthActionResponse>('/auth/logout')

    return response.data
}
