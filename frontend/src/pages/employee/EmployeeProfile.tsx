import { useAuth } from '../../components/auth/useAuth'
import { fetchEmployee, useEmployeeResource } from './employeeData'
import EmployeeLoadState from './EmployeeLoadState'

export default function EmployeeProfile() {
    const { user } = useAuth()
    const { data: employee, loading, error, reload } = useEmployeeResource(user?.employee_id ?? null, fetchEmployee)

    return (
        <>
            <h1 className="mb-6 text-2xl font-semibold text-white">My Profile</h1>
            {employee ? (
                <dl className="grid gap-5 rounded-2xl border border-[#353943] bg-[#20232B] p-6 sm:grid-cols-2">
                    {[
                        ['Name', employee.name],
                        ['Work email', employee.email],
                        ['Department', employee.department],
                        ['Role', employee.role],
                        ['Joining date', employee.joining_date],
                        ['Technical skills', employee.technical_skills?.join(', ')],
                        ['Technology stack', employee.technology_stack?.join(', ')],
                    ].filter(([, value]) => value).map(([label, value]) => (
                        <div key={label} className="min-w-0">
                            <dt className="text-sm text-[#A7ADBB]">{label}</dt>
                            <dd className="mt-1 break-words text-white">{value}</dd>
                        </div>
                    ))}
                </dl>
            ) : <EmployeeLoadState loading={loading} error={error} retry={reload} />}
        </>
    )
}
