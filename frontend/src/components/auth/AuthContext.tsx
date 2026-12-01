
import {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useState,
    type ReactNode,
} from 'react'

import {
    getCurrentUser,
    login as loginRequest,
    logout as logoutRequest,
    type CurrentUser,
    type LoginCredentials,
} from '../../services/authApi'



interface AuthContextValue {
    user: CurrentUser | null
    loading: boolean
    isAuthenticated: boolean
    login: (credentials: LoginCredentials) => Promise<CurrentUser>
    logout: () => Promise<void>
    refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
    const [user, setUser] = useState<CurrentUser | null>(null)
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

    const login = async (credentials: LoginCredentials) => {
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

export function useAuth() {
    const context = useContext(AuthContext)

    if (!context) {
        throw new Error('useAuth must be used within an AuthProvider')
    }

    return context
}
