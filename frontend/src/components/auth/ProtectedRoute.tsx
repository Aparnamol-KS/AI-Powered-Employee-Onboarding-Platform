
import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from './AuthContext'
import type { UserRole } from '../../services/authApi'

interface ProtectedRouteProps {
    allowedRoles?: UserRole[]
}

const roleHome: Record<UserRole, string> = {
    employee: '/employee',
    manager: '/manager',
    admin: '/admin',
}

export default function ProtectedRoute({
    allowedRoles,
}: ProtectedRouteProps) {
    const { user, loading } = useAuth()
    const location = useLocation()

    if (loading) {
        return (
            <div className="flex min-h-screen items-center justify-center text-gray-400">
                Checking authentication...
            </div>
        )
    }

    if (!user) {
        return (
            <Navigate
                to="/login"
                state={{ from: location }}
                replace
            />
        )
    }

    if (allowedRoles && !allowedRoles.includes(user.role)) {
        return <Navigate to={roleHome[user.role]} replace />
    }

    return <Outlet />
}
