import type { Task } from '../../types/onboardingPlan'

type TaskListProps = {
  tasks: Task[]
  completingTaskIds: ReadonlySet<number>
  completionErrors: Readonly<Record<number, string>>
  onCompleteTask: (taskId: number) => void
}

export function TaskList({
  tasks,
  completingTaskIds,
  completionErrors,
  onCompleteTask,
}: TaskListProps) {
  if (tasks.length === 0) {
    return (
      <p className="rounded-lg border border-[#353943] bg-[#252933] px-4 py-5 text-center text-sm text-[#A7ADBB]">
        This plan does not contain any tasks yet.
      </p>
    )
  }

  const orderedTasks = [...tasks].sort((first, second) => (
    first.position - second.position || first.id - second.id
  ))
  const tasksById = new Map(orderedTasks.map((task) => [task.id, task]))

  return (
    <ol className="divide-y divide-[#353943] overflow-hidden rounded-lg border border-[#353943] bg-[#252933]">
      {orderedTasks.map((task) => {
        const prerequisite = task.depends_on_task_id === null
          ? null
          : tasksById.get(task.depends_on_task_id)

        return (
          <li key={task.id} className="flex min-w-0 gap-3 px-3 py-3 sm:px-4">
            <span
              className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full text-xs font-semibold ${
                task.status === 'completed'
                  ? 'bg-emerald-400/15 text-emerald-300'
                  : 'bg-[#3A3F4A] text-[#C4CAD5]'
              }`}
              aria-label={`Task ${task.position}`}
            >
              {task.position}
            </span>

            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <h3 className="min-w-0 break-words text-sm font-medium text-[#F1F3F8] [overflow-wrap:anywhere]">
                  {task.title}
                </h3>
                <span className={`shrink-0 text-xs font-medium ${task.status === 'completed' ? 'text-emerald-300' : 'text-[#A7ADBB]'}`}>
                  {task.status === 'completed' ? 'Completed' : 'Pending'}
                </span>
              </div>

              <p className="mt-1 break-words text-sm leading-6 text-[#A7ADBB] [overflow-wrap:anywhere]">
                {task.description?.trim() || 'No description provided.'}
              </p>

              {task.depends_on_task_id !== null && (
                <p className="mt-2 break-words text-xs leading-5 text-[#858C9A] [overflow-wrap:anywhere]">
                  Prerequisite:{' '}
                  {prerequisite
                    ? `${prerequisite.title} (${prerequisite.status})`
                    : `Task #${task.depends_on_task_id} unavailable`}
                </p>
              )}

              {task.status === 'pending' && (
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                  {completionErrors[task.id] ? (
                    <p className="text-xs leading-5 text-rose-300" role="alert">{completionErrors[task.id]}</p>
                  ) : <span />}
                  <button
                    type="button"
                    onClick={() => onCompleteTask(task.id)}
                    disabled={completingTaskIds.has(task.id)}
                    className="inline-flex min-h-8 items-center gap-2 rounded-lg border border-[#505665] px-3 py-1.5 text-xs font-medium text-[#E2E5EC] transition hover:border-indigo-300/60 hover:bg-indigo-400/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 disabled:cursor-wait disabled:opacity-60"
                  >
                    {completingTaskIds.has(task.id) && (
                      <svg className="size-3.5 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 0 1 8-8V0C5.373 0 0 5.373 0 12h4z" />
                      </svg>
                    )}
                    {completingTaskIds.has(task.id) ? 'Completing…' : 'Complete task'}
                  </button>
                </div>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
