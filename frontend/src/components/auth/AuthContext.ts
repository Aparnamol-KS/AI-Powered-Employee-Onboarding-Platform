import { createContext } from 'react'
import type { CurrentUser, LoginCredentials } from '../../services/authApi'

export interface AuthContextValue {
    user: CurrentUser | null
    loading: boolean
    isAuthenticated: boolean
    login: (credentials: LoginCredentials) => Promise<CurrentUser>
    logout: () => Promise<void>
    refreshUser: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined)