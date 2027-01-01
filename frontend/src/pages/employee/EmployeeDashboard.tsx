import { Link } from 'react-router-dom'
import EmployeeLoadState from './EmployeeLoadState'
import { useEmployeeData } from './employeeData'

export default function EmployeeDashboard() {
    const { data, loading, error, reload } = useEmployeeData()
    if (!data) return <EmployeeLoadState loading={loading} error={error} retry={reload} />

    const allTasks = data.plans.flatMap((plan) => plan.tasks)
    const completedTasks = allTasks.filter((task) => task.status === 'completed').length
    const totalTasks = allTasks.length
    const progress = totalTasks ? Math.round((completedTasks / totalTasks) * 100) : 0

    return (
        <>
            <header className="mb-7">
                <h1 className="text-2xl font-semibold text-white md:text-3xl">
                    Welcome, {data.employee.name.trim().split(/\s+/)[0]}
                </h1>
            </header>
            {error && <p role="alert" className="mb-5 text-sm text-red-300">{error}</p>}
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
                        <Link
                            to="/employee/tasks"
                            className="mt-5 inline-block rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500"
                        >
                            View My Tasks
                        </Link>
                    </>
                ) : (
                    <p className="mt-3 text-sm text-gray-400">
                        {totalTasks > 0
                            ? 'No onboarding tasks are currently available.'
                            : 'No onboarding tasks have been assigned yet.'}
                    </p>
                )}
            </section>
        </>
    )
}
