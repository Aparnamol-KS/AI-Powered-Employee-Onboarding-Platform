import { useRef, useState } from 'react'
import { completeTask } from '../../services/taskApi'
import type { Task } from '../../types/onboardingPlan'
import { getTaskCompletionErrorMessage } from '../../utils/apiErrors'
import EmployeeLoadState from './EmployeeLoadState'
import { useEmployeeData } from './employeeData'

export default function EmployeeTasks() {
    const { data, loading, error, reload } = useEmployeeData()
    const [actionError, setActionError] = useState('')
    const [completingTaskId, setCompletingTaskId] = useState<number | null>(null)
    const completing = useRef(false)

    async function handleCompleteTask(taskId: number) {
        if (completing.current) return
        completing.current = true
        setCompletingTaskId(taskId)
        setActionError('')
        try {
            await completeTask(taskId)
            await reload()
        } catch (err) {
            setActionError(getTaskCompletionErrorMessage(err))
        } finally {
            completing.current = false
            setCompletingTaskId(null)
        }
    }

    if (!data) return <EmployeeLoadState loading={loading} error={error} retry={reload} />

    return (
        <>
            {(actionError || error) && (
                <p role="alert" className="mb-5 rounded-lg border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-300">
                    {actionError || error}
                </p>
            )}
            <section className="space-y-6">
                <div>
                    <h1 className="text-2xl font-semibold text-white">
                        My Tasks
                    </h1>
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
                                <h2 className="font-semibold text-white">
                                    {plan.title}
                                </h2>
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
        </>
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

