import { useCallback, useEffect, useRef, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { getEmployees } from '../../services/employeeApi'
import { getEmployeePlans, getPlanDetails } from '../../services/onboardingPlanApi'
import { getNextTask } from '../../services/taskApi'
import type { Employee } from '../../types/employee'
import type { OnboardingPlanDetail, Task } from '../../types/onboardingPlan'
import { getApiErrorMessage } from '../../utils/apiErrors'

export async function fetchEmployee(employeeId: number | null): Promise<Employee> {
    if (employeeId === null) throw new Error('Your account is not linked to an employee profile.')

    const employees = await getEmployees()
    const employee = employees.find((item) => item.id === employeeId)
    if (!employee) throw new Error('Employee profile could not be found.')
    return employee
}

type EmployeeData = {
    employee: Employee
    plans: OnboardingPlanDetail[]
    nextTask: Task | null
}

export async function fetchEmployeeData(employeeId: number | null): Promise<EmployeeData> {
    const employee = await fetchEmployee(employeeId)
    const summaries = await getEmployeePlans(employee.id)
    const [plans, nextTasks] = await Promise.all([
        Promise.all(summaries.map((plan) => getPlanDetails(plan.id))),
        Promise.all(summaries.map((plan) => getNextTask(plan.id))),
    ])

    return { employee, plans, nextTask: nextTasks.find(({ task }) => task !== null)?.task ?? null }
}

export function useEmployeeResource<T>(employeeId: number | null, fetchResource: (id: number | null) => Promise<T>) {
    const [data, setData] = useState<T | null>(null)
    const [error, setError] = useState('')
    const [loading, setLoading] = useState(true)
    const latestRequest = useRef(0)

    const reload = useCallback(() => {
        const request = ++latestRequest.current
        return fetchResource(employeeId)
            .then((result) => {
                if (request === latestRequest.current) {
                    setData(result)
                    setError('')
                }
            })
            .catch((err: unknown) => {
                if (request === latestRequest.current) {
                    setError(getApiErrorMessage(err, 'Unable to load your employee information.'))
                }
            })
            .finally(() => {
                if (request === latestRequest.current) setLoading(false)
            })
    }, [employeeId, fetchResource])

    useEffect(() => {
        void reload()
        return () => { latestRequest.current += 1 }
    }, [reload])

    return { data, error, loading, reload }
}

export function useEmployeeData() {
    return useOutletContext<ReturnType<typeof useEmployeeResource<EmployeeData>>>()
}
