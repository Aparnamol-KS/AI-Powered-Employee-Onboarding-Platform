import type { OnboardingPlan } from '../../types/onboardingPlan'

type PlanSelectorProps = {
  plans: OnboardingPlan[]
  selectedPlanId: number | null
  onSelectPlan: (planId: number) => void
}

function formatCreatedDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? 'Date unavailable'
    : date.toLocaleDateString(undefined, { dateStyle: 'medium' })
}

export function PlanSelector({ plans, selectedPlanId, onSelectPlan }: PlanSelectorProps) {
  if (plans.length === 0) {
    return (
      <div className="rounded-xl border border-[#353943] bg-[#20232B] px-4 py-6 text-center text-sm text-[#A7ADBB]">
        This employee does not have an onboarding plan yet.
      </div>
    )
  }

  return (
    <ul className="scrollbar-hidden max-h-[min(35dvh,20rem)] space-y-2 overflow-y-auto pr-1">
      {plans.map((plan) => {
        const isSelected = plan.id === selectedPlanId

        return (
          <li key={plan.id}>
            <button
              type="button"
              aria-pressed={isSelected}
              onClick={() => onSelectPlan(plan.id)}
              className={`w-full rounded-xl border px-4 py-3 text-left transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 ${
                isSelected
                  ? 'border-indigo-400/60 bg-indigo-400/10'
                  : 'border-[#353943] bg-[#20232B] hover:border-[#505665] hover:bg-[#252933]'
              }`}
            >
              <span className="block break-words text-sm font-semibold text-[#F1F3F8]">{plan.title}</span>
              <span className="mt-1 block text-xs text-[#A7ADBB]">Created {formatCreatedDate(plan.created_at)}</span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
