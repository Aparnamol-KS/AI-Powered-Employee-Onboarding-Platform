import { Outlet } from 'react-router-dom'
import { useAuth } from '../../components/auth/useAuth'
import { fetchEmployeeData, useEmployeeResource } from './employeeData'

export default function EmployeeOnboarding() {
    const { user } = useAuth()
    const resource = useEmployeeResource(user?.employee_id ?? null, fetchEmployeeData)
    return <Outlet context={resource} />
}
