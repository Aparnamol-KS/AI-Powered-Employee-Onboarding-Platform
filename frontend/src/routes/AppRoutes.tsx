
import { Navigate, Route, Routes } from 'react-router-dom'

import { useAuth } from '../components/auth/AuthContext'
import ProtectedRoute from '../components/auth/ProtectedRoute'
import App from '../App'
import type { UserRole } from '../services/authApi'

import Login from '../pages/Login'

function RoleRedirect() {
    const { user } = useAuth()

    if (!user) {
        return <Navigate to="/login" replace />
    }

    const destinations: Record<UserRole, string> = {
        employee: '/employee',
        manager: '/manager',
        admin: '/admin',
    }

    return <Navigate to={destinations[user.role]} replace />
}


function ActivationPlaceholder() {
    return <div>Invitation activation page will be implemented next.</div>
}

function EmployeePlaceholder() {
    return <div>Employee dashboard will be implemented next.</div>
}

function ManagerPlaceholder() {
    return <div>Manager dashboard will be implemented next.</div>
}

export default function AppRoutes() {
    return (
        <Routes>
            <Route path="/" element={<RoleRedirect />} />
            <Route path="/login" element={<Login />} />
            <Route path="/activate" element={<ActivationPlaceholder />} />

            <Route element={<ProtectedRoute allowedRoles={['employee']} />}>
                <Route path="/employee" element={<EmployeePlaceholder />} />
            </Route>

            <Route element={<ProtectedRoute allowedRoles={['manager']} />}>
                <Route path="/manager" element={<ManagerPlaceholder />} />
            </Route>

            <Route element={<ProtectedRoute allowedRoles={['admin']} />}>
                <Route path="/admin/*" element={<App />} />
            </Route>

            <Route path="*" element={<RoleRedirect />} />
        </Routes>
    )
}
