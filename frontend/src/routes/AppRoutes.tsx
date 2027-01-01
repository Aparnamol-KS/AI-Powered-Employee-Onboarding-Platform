
import { Navigate, Route, Routes } from 'react-router-dom'

import { useAuth } from '../components/auth/useAuth'
import ProtectedRoute from '../components/auth/ProtectedRoute'
import AdminLayout from '../pages/admin/AdminLayout'
import type { UserRole } from '../services/authApi'

import Login from '../pages/Login'
import EmployeeDashboard from '../pages/employee/EmployeeDashboard'
import EmployeeLayout from '../pages/employee/EmployeeLayout'
import EmployeeOnboarding from '../pages/employee/EmployeeOnboarding'
import EmployeeProfile from '../pages/employee/EmployeeProfile'
import EmployeeTasks from '../pages/employee/EmployeeTasks'
import EmployeeAgentChat from '../components/agent/EmployeeAgentChat'
import Activate from '../pages/Activate'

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


function ManagerPlaceholder() {
    return <div>Manager dashboard will be implemented next.</div>
}

export default function AppRoutes() {
    return (
        <Routes>
            <Route path="/" element={<RoleRedirect />} />
            <Route path="/login" element={<Login />} />
            <Route path="/activate" element={<Activate />} />

            <Route element={<ProtectedRoute allowedRoles={['employee']} />}>
                <Route path="/employee" element={<EmployeeLayout />}>
                    <Route element={<EmployeeOnboarding />}>
                        <Route index element={<EmployeeDashboard />} />
                        <Route path="tasks" element={<EmployeeTasks />} />
                    </Route>
                    <Route path="coworker" element={<EmployeeAgentChat />} />
                    <Route path="profile" element={<EmployeeProfile />} />
                </Route>
            </Route>

            <Route element={<ProtectedRoute allowedRoles={['manager']} />}>
                <Route path="/manager" element={<ManagerPlaceholder />} />
            </Route>

            <Route element={<ProtectedRoute allowedRoles={['admin']} />}>
                <Route path="/admin/*" element={<AdminLayout />} />
            </Route>

            <Route path="*" element={<RoleRedirect />} />
        </Routes>
    )
}
