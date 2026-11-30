import type { Task } from '../../types/onboardingPlan'

type ProgressOverviewProps = {
  tasks: Task[]
}

export function ProgressOverview({ tasks }: ProgressOverviewProps) {
  const totalTasks = tasks.length
  const completedTasks = tasks.filter((task) => task.status === 'completed').length
  const pendingTasks = tasks.filter((task) => task.status === 'pending').length
  const percentage = totalTasks === 0 ? 0 : Math.round((completedTasks / totalTasks) * 100)

  return (
    <section aria-label="Onboarding progress" className="rounded-xl border border-[#353943] bg-[#252933] p-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-[#858C9A]">Overall progress</p>
          <p className="mt-1 text-2xl font-semibold tracking-tight text-[#F1F3F8]">{percentage}%</p>
        </div>
        <p className="text-sm text-[#A7ADBB]">
          {completedTasks} of {totalTasks} tasks complete
        </p>
      </div>

      <div
        className="mt-4 h-2 overflow-hidden rounded-full bg-[#3A3F4A]"
        role="progressbar"
        aria-label="Task completion"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percentage}
        aria-valuetext={`${percentage}% complete`}
      >
        <div
          className="h-full rounded-full bg-indigo-400"
          style={{ width: `${percentage}%` }}
        />
      </div>

      <dl className="mt-4 flex gap-5 text-sm">
        <div>
          <dt className="text-xs text-[#858C9A]">Completed</dt>
          <dd className="mt-1 font-medium text-emerald-300">{completedTasks}</dd>
        </div>
        <div>
          <dt className="text-xs text-[#858C9A]">Pending</dt>
          <dd className="mt-1 font-medium text-[#D4D8E1]">{pendingTasks}</dd>
        </div>
        <div>
          <dt className="text-xs text-[#858C9A]">Total</dt>
          <dd className="mt-1 font-medium text-[#D4D8E1]">{totalTasks}</dd>
        </div>
      </dl>
    </section>
  )
}
