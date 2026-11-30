import type { Task } from '../../types/onboardingPlan'

type NextTaskProps = {
  task: Task | null
  isLoading: boolean
  error: string | null
  onRetry: () => void
  onOpenPlan: () => void
}

export function NextTask({ task, isLoading, error, onRetry, onOpenPlan }: NextTaskProps) {
  return (
    <section aria-labelledby="next-task-title" className="rounded-xl border border-[#353943] bg-[#20232B] p-4 sm:p-5">
      <h2 id="next-task-title" className="text-xs font-semibold uppercase tracking-wide text-[#858C9A]">Up Next</h2>

      {isLoading ? (
        <p className="mt-4 text-sm text-[#A7ADBB]" role="status">Finding the next task…</p>
      ) : error ? (
        <div className="mt-4 text-sm text-rose-200" role="alert">
          <p>{error}</p>
          <button type="button" onClick={onRetry} className="mt-3 rounded-lg bg-[#353943] px-3 py-2 font-medium text-white hover:bg-[#414754] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">
            Try again
          </button>
        </div>
      ) : task === null ? (
        <p className="mt-4 text-sm leading-6 text-[#A7ADBB]">
          No task is available right now. The plan may be complete, or remaining tasks may be waiting on prerequisites.
        </p>
      ) : (
        <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-indigo-400/15 text-sm font-semibold text-indigo-200" aria-label={`Task ${task.position}`}>
              {task.position}
            </span>
            <div className="min-w-0">
              <h3 className="break-words font-medium text-[#F1F3F8] [overflow-wrap:anywhere]">{task.title}</h3>
              {task.description?.trim() && (
                <p className="mt-1 break-words text-sm leading-6 text-[#A7ADBB] [overflow-wrap:anywhere]">{task.description}</p>
              )}
            </div>
          </div>
          <button type="button" onClick={onOpenPlan} className="shrink-0 rounded-lg border border-[#505665] px-3 py-2 text-sm font-medium text-[#E2E5EC] transition hover:border-indigo-300/60 hover:bg-indigo-400/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">
            Open plan
          </button>
        </div>
      )}
    </section>
  )
}
