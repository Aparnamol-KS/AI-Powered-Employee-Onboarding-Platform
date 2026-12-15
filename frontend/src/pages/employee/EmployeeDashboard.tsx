
import { useCallback, useEffect, useState } from 'react'
import EmployeeAgentChat from '../../components/agent/EmployeeAgentChat'
import { useAuth } from '../../components/auth/useAuth'
import { getEmployees } from '../../services/employeeApi'
import {
    getEmployeePlans,
    getPlanDetails,
} from '../../services/onboardingPlanApi'
import { getNextTask, completeTask } from '../../services/taskApi'
import { getApiErrorMessage, getTaskCompletionErrorMessage } from '../../utils/apiErrors'
import type { Employee } from '../../types/employee'
import type {
    OnboardingPlan,
    OnboardingPlanDetail,
    Task,
} from '../../types/onboardingPlan'

type DashboardData = {
    employee: Employee
    plans: OnboardingPlanDetail[]
    nextTask: Task | null
}

async function fetchDashboardData(employeeId: number): Promise<DashboardData> {
    const employees = await getEmployees()

    const employee = employees.find(
        (item) => item.id === employeeId,
    )

    if (!employee) {
        throw new Error('Employee profile could not be found.')
    }

    const plans: OnboardingPlan[] =
        await getEmployeePlans(employee.id)

    const planDetails = await Promise.all(
        plans.map((plan) => getPlanDetails(plan.id)),
    )

    const nextTasks = await Promise.all(
        plans.map((plan) => getNextTask(plan.id)),
    )

    const nextTask =
        nextTasks.find((result) => result.task !== null)?.task ?? null

    return {
        employee,
        plans: planDetails,
        nextTask,
    }
}

export default function EmployeeDashboard() {
    const { user, logout } = useAuth()

    const [data, setData] = useState<DashboardData | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [completingTaskId, setCompletingTaskId] = useState<number | null>(null)

    const employeeId = user?.employee_id

    const loadDashboard = useCallback(async () => {
        if (!employeeId) {
            setError('Your account is not linked to an employee profile.')
            setLoading(false)
            return
        }

        try {
            setError('')

            const dashboard = await fetchDashboardData(employeeId)
            setData(dashboard)
        } catch (err) {
            setError(getApiErrorMessage(err, 'Unable to load your dashboard.'))
        } finally {
            setLoading(false)
        }
    }, [employeeId])

    useEffect(() => {
        let active = true

        async function initializeDashboard() {
            try {
                if (!employeeId) {
                    throw new Error(
                        'Your account is not linked to an employee profile.',
                    )
                }

                const dashboard = await fetchDashboardData(employeeId)

                if (!active) return

                setData(dashboard)
                setError('')
            } catch (err) {
                if (active) {
                    setError(
                        getApiErrorMessage(err, 'Unable to load your dashboard.'),
                    )
                }
            } finally {
                if (active) {
                    setLoading(false)
                }
            }
        }

        void initializeDashboard()

        return () => {
            active = false
        }
    }, [employeeId])

    async function handleCompleteTask(taskId: number) {
        try {
            setCompletingTaskId(taskId)
            setError('')

            await completeTask(taskId)
            await loadDashboard()
        } catch (err) {
            setError(getTaskCompletionErrorMessage(err))
        } finally {
            setCompletingTaskId(null)
        }
    }

    if (loading) {
        return (
            <div className="flex min-h-screen items-center justify-center bg-[#111318] text-gray-400">
                Loading your dashboard...
            </div>
        )
    }

    if (!data) {
        return (
            <div className="flex items-center justify-center bg-[#111318] p-6 text-gray-300">
                <div className="max-w-md text-center">
                    <h2 className="mb-3 text-xl font-semibold text-white">
                        Dashboard unavailable
                    </h2>
                    <p>{error || 'Unable to load your employee profile.'}</p>
                    <button
                        onClick={() => void loadDashboard()}
                        className="mt-5 rounded-lg bg-indigo-600 px-5 py-2 text-white hover:bg-indigo-500"
                    >
                        Retry
                    </button>
                </div>
            </div>
        )
    }

    const allTasks = data.plans.flatMap((plan) => plan.tasks)
    const completedTasks = allTasks.filter(
        (task) => task.status === 'completed',
    ).length

    const totalTasks = allTasks.length
    const progress = totalTasks
        ? Math.round((completedTasks / totalTasks) * 100)
        : 0

    return (
        <div className="employee-dashboard-shell h-dvh overflow-hidden bg-[#111318] text-gray-200">

            {/* Sidebar */}
            <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-white/10 bg-[#171a21] p-6 lg:flex lg:flex-col">
                <h1 className="text-xl font-bold text-white">OnboardIQ</h1>
                <p className="mt-1 text-xs text-gray-500">
                    Employee workspace
                </p>

                <nav className="mt-10 flex-1 space-y-2">
                    <a
                        href="#overview"
                        className="block rounded-lg bg-indigo-600/15 px-4 py-3 text-sm font-medium text-indigo-400"
                    >
                        Overview
                    </a>
                    <a
                        href="#tasks"
                        className="block rounded-lg px-4 py-3 text-sm text-gray-400 hover:bg-white/5 hover:text-white"
                    >
                        My Tasks
                    </a>
                    <a
                        href="#next-task"
                        className="block rounded-lg px-4 py-3 text-sm text-gray-400 hover:bg-white/5 hover:text-white"
                    >
                        Next Task
                    </a>
                    <a
                        href="#coworker"
                        className="block rounded-lg px-4 py-3 text-sm text-gray-400 hover:bg-white/5 hover:text-white"
                    >
                        AI Coworker
                    </a>
                </nav>

                <div className="mt-auto border-t border-white/10 pt-5">
                    <p className="truncate text-sm font-medium text-white">
                        {data.employee.name}
                    </p>
                    <p className="mt-1 text-xs text-gray-500">
                        {data.employee.role}
                    </p>
                    <button
                        onClick={() => void logout()}
                        className="mt-5 text-sm text-gray-400 hover:text-red-400"
                    >
                        Sign out
                    </button>
                </div>
            </aside>

            {/* Main content */}
            <main className="h-full min-w-0 overflow-y-auto scrollbar-hidden p-5 lg:ml-64 md:p-8 xl:p-10">
                <div className="grid min-w-0 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(19rem,0.78fr)]">
                    <div className="min-w-0">
                        <header
                            id="overview"
                            className="mb-9 flex flex-wrap items-center justify-between gap-4"
                        >
                            <div>
                                <p className="text-sm text-gray-500">
                                    Employee workspace / Overview
                                </p>
                                <h2 className="mt-2 text-2xl font-semibold text-white md:text-3xl">
                                    Welcome, {data.employee.name.split(' ')[0]}
                                </h2>
                                <p className="mt-2 text-sm text-gray-400">
                                    Here is your onboarding progress.
                                </p>
                            </div>

                            <button
                                onClick={() => void logout()}
                                className="rounded-lg border border-white/10 px-4 py-2 text-sm text-gray-300 hover:bg-white/5 lg:hidden"
                            >
                                Sign out
                            </button>
                        </header>

                        {error && (
                            <div
                                role="alert"
                                className="mb-6 rounded-lg border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-300"
                            >
                                {error}
                            </div>
                        )}

                        {/* Employee information */}
                        <section className="mb-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                            <InfoCard label="Department" value={data.employee.department} />
                            <InfoCard label="Role" value={data.employee.role} />
                            <InfoCard label="Onboarding plans" value={String(data.plans.length)} />
                        </section>

                        {/* Progress */}
                        <section className="mb-7 rounded-2xl border border-white/10 bg-[#1b1e26] p-6">
                            <div className="flex flex-wrap items-center justify-between gap-3">
                                <div>
                                    <h3 className="font-semibold text-white">
                                        Onboarding progress
                                    </h3>
                                    <p className="mt-1 text-sm text-gray-500">
                                        Your overall task completion
                                    </p>
                                </div>
                                <span className="text-2xl font-semibold text-indigo-400">
                                    {progress}%
                                </span>
                            </div>

                            <div className="mt-5 h-2 overflow-hidden rounded-full bg-white/10">
                                <div
                                    className="h-full rounded-full bg-indigo-500 transition-all"
                                    style={{ width: `${progress}%` }}
                                />
                            </div>

                            <p className="mt-3 text-sm text-gray-400">
                                {completedTasks} of {totalTasks} tasks completed
                            </p>
                        </section>

                        {/* Next task */}
                        <section
                            id="next-task"
                            className="mb-7 rounded-2xl border border-indigo-500/20 bg-indigo-500/5 p-6"
                        >
                            <p className="text-xs font-medium uppercase tracking-wider text-indigo-400">
                                Recommended next task
                            </p>

                            {data.nextTask ? (
                                <>
                                    <h3 className="mt-3 text-xl font-semibold text-white">
                                        {data.nextTask.title}
                                    </h3>
                                    <p className="mt-2 text-sm text-gray-400">
                                        {data.nextTask.description ||
                                            'Continue with your next onboarding activity.'}
                                    </p>
                                    <button
                                        onClick={() => void handleCompleteTask(data.nextTask!.id)}
                                        disabled={completingTaskId !== null}
                                        className="mt-5 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                                    >
                                        {completingTaskId === data.nextTask.id
                                            ? 'Completing...'
                                            : 'Mark as completed'}
                                    </button>
                                </>
                            ) : (
                                <p className="mt-3 text-sm text-gray-400">
                                    {totalTasks > 0
                                        ? 'All available onboarding tasks are completed.'
                                        : 'No onboarding tasks have been assigned yet.'}
                                </p>
                            )}
                        </section>

                        {/* Plans and tasks */}
                        <section id="tasks" className="space-y-6">
                            <div>
                                <h3 className="text-xl font-semibold text-white">
                                    My onboarding tasks
                                </h3>
                                <p className="mt-1 text-sm text-gray-500">
                                    Track your assigned onboarding activities.
                                </p>
                            </div>

                            {data.plans.length === 0 && (
                                <div className="rounded-xl border border-white/10 bg-[#1b1e26] p-6 text-sm text-gray-400">
                                    No onboarding plans have been assigned yet.
                                </div>
                            )}

                            {data.plans.map((plan) => {
                                const orderedTasks = [...plan.tasks].sort(
                                    (first, second) => first.position - second.position || first.id - second.id,
                                )
                                const tasksById = new Map(
                                    orderedTasks.map((task) => [task.id, task]),
                                )

                                return (
                                    <div
                                        key={plan.id}
                                        className="rounded-2xl border border-white/10 bg-[#1b1e26] p-6"
                                    >
                                        <div className="mb-5 flex items-center justify-between gap-3">
                                            <h4 className="font-semibold text-white">
                                                {plan.title}
                                            </h4>
                                            <span className="text-xs text-gray-500">
                                                {plan.tasks.filter(
                                                    (task) => task.status === 'completed',
                                                ).length}
                                                /{plan.tasks.length} completed
                                            </span>
                                        </div>

                                        {plan.tasks.length === 0 ? (
                                            <p className="text-sm text-gray-500">
                                                No tasks in this plan yet.
                                            </p>
                                        ) : (
                                            <div className="space-y-3">
                                                {orderedTasks.map((task) => (
                                                    <TaskRow
                                                        key={task.id}
                                                        task={task}
                                                        prerequisite={task.depends_on_task_id === null
                                                            ? null
                                                            : tasksById.get(task.depends_on_task_id)}
                                                        completing={completingTaskId === task.id}
                                                        disabled={completingTaskId !== null}
                                                        onComplete={() => void handleCompleteTask(task.id)}
                                                    />
                                                ))}
                                            </div>
                                        )}
                                    </div>
                                )
                            })}
                        </section>
                    </div>
                    <EmployeeAgentChat onRequestSettled={loadDashboard} />
                </div>
            </main>

        </div>
    )
}

function InfoCard({ label, value }: { label: string; value: string }) {
    return (
        <div className="rounded-xl border border-white/10 bg-[#1b1e26] p-5">
            <p className="text-sm text-gray-500">{label}</p>
            <p className="mt-2 font-semibold text-white">{value}</p>
        </div>
    )
}

function TaskRow({
    task,
    prerequisite,
    completing,
    disabled,
    onComplete,
}: {
    task: Task
    prerequisite: Task | null | undefined
    completing: boolean
    disabled: boolean
    onComplete: () => void
}) {
    return (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-white/5 bg-[#151820] p-4">
            <div className="min-w-0 flex-1">
                <p
                    className={`font-medium ${task.status === 'completed'
                        ? 'text-gray-500 line-through'
                        : 'text-gray-200'
                        }`}
                >
                    {task.title}
                </p>
                {task.description && (
                    <p className="mt-1 text-sm text-gray-500">
                        {task.description}
                    </p>
                )}
                {task.depends_on_task_id !== null && (
                    <p className="mt-2 text-xs text-gray-500">
                        Prerequisite: {prerequisite
                            ? `${prerequisite.title} (${prerequisite.status === 'completed' ? 'completed' : 'pending'})`
                            : 'This prerequisite could not be found in this plan.'}
                    </p>
                )}
            </div>

            {task.status === 'completed' ? (
                <span className="text-xs font-medium text-emerald-400">
                    Completed
                </span>
            ) : (
                <button
                    onClick={onComplete}
                    disabled={disabled}
                    className="rounded-lg border border-indigo-500/30 px-3 py-2 text-xs text-indigo-300 hover:bg-indigo-500/10 disabled:opacity-50"
                >
                    {completing ? 'Updating...' : 'Complete'}
                </button>
            )}
        </div>
    )
}
