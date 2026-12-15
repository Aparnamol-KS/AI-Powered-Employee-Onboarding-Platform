import {
    useCallback,
    useEffect,
    useState,
    type ReactNode,
} from 'react'

import {
    getCurrentUser,
    login as loginRequest,
    logout as logoutRequest,
} from '../../services/authApi'

import { AuthContext, type AuthContextValue } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
    const [user, setUser] = useState<AuthContextValue['user']>(null)
    const [loading, setLoading] = useState(true)

    const refreshUser = useCallback(async () => {
        try {
            const currentUser = await getCurrentUser()
            setUser(currentUser)
        } catch {
            setUser(null)
        }
    }, [])

    useEffect(() => {
        const initializeAuth = async () => {
            await refreshUser()
            setLoading(false)
        }

        void initializeAuth()
    }, [refreshUser])

    const login = async (credentials: Parameters<AuthContextValue['login']>[0]) => {
        await loginRequest(credentials)

        const currentUser = await getCurrentUser()
        setUser(currentUser)

        return currentUser
    }

    const logout = async () => {
        try {
            await logoutRequest()
        } finally {
            setUser(null)
        }
    }

    return (
        <AuthContext.Provider
            value={{
                user,
                loading,
                isAuthenticated: user !== null,
                login,
                logout,
                refreshUser,
            }}
        >
            {children}
        </AuthContext.Provider>
    )
}