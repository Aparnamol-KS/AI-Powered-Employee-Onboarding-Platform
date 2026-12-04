import axios from 'axios'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { generateEmployeePlan, getEmployeePlans, getPlanDetails } from '../../services/onboardingPlanApi'
import { getEmployees } from '../../services/employeeApi'
import type { Employee } from '../../types/employee'
import type { OnboardingPlan, OnboardingPlanDetail, Task } from '../../types/onboardingPlan'

function requestError(error: unknown, fallback: string): string {
  if (axios.isAxiosError<{ detail?: string }>(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
  }
  if (error instanceof Error && error.message.includes('invalid plan details')) {
    return error.message
  }
  return fallback
}

function orderedTasks(tasks: Task[]): Task[] {
  return [...tasks].sort((left, right) => left.position - right.position || left.id - right.id)
}

export default function OnboardingPlanManagement() {
  const navigate = useNavigate()
  const [employees, setEmployees] = useState<Employee[]>([])
  const [employeesLoading, setEmployeesLoading] = useState(true)
  const [employeesError, setEmployeesError] = useState('')
  const [employeeRetry, setEmployeeRetry] = useState(0)
  const [selectedEmployeeId, setSelectedEmployeeId] = useState<number | null>(null)
  const selectedEmployeeIdRef = useRef<number | null>(selectedEmployeeId)
  useEffect(() => {
    selectedEmployeeIdRef.current = selectedEmployeeId
  }, [selectedEmployeeId])
  const selectedEmployee = employees.find((employee) => employee.id === selectedEmployeeId) ?? null

  const [plans, setPlans] = useState<OnboardingPlan[]>([])
  const [plansLoading, setPlansLoading] = useState(false)
  const [plansError, setPlansError] = useState('')
  const [planRetry, setPlanRetry] = useState(0)
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null)
  const [detailsByPlanId, setDetailsByPlanId] = useState<Record<number, OnboardingPlanDetail>>({})
  const [detailsLoading, setDetailsLoading] = useState(false)
  const [detailsError, setDetailsError] = useState('')
  const [detailRetry, setDetailRetry] = useState(0)
  const [generating, setGenerating] = useState(false)
  const [generationError, setGenerationError] = useState('')
  const [success, setSuccess] = useState('')

  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId) ?? null
  const selectedTemplateId = selectedEmployee?.template_id ?? selectedEmployee?.onboarding_template?.id ?? null
  const templateAlreadyAssigned = selectedTemplateId !== null
    && plans.some((plan) => plan.template_id === selectedTemplateId)
  const planDetails = selectedPlanId === null ? null : detailsByPlanId[selectedPlanId] ?? null
  const tasks = useMemo(
    () => orderedTasks(planDetails?.tasks ?? []),
    [planDetails],
  )
  const taskTitles = useMemo(
    () => new Map(tasks.map((task) => [task.id, task.title])),
    [tasks],
  )

  useEffect(() => {
    let current = true
    setEmployeesLoading(true)
    setEmployeesError('')
    getEmployees()
      .then((result) => {
        if (!current) return
        setEmployees(result)
        setSelectedEmployeeId((selectedId) => (
          selectedId !== null && result.some((employee) => employee.id === selectedId)
            ? selectedId
            : result[0]?.id ?? null
        ))
      })
      .catch((error: unknown) => {
        if (current) setEmployeesError(requestError(error, 'Could not load employees. Please try again.'))
      })
      .finally(() => {
        if (current) setEmployeesLoading(false)
      })

    return () => { current = false }
  }, [employeeRetry])

  useEffect(() => {
    let current = true
    setPlans([])
    setSelectedPlanId(null)
    setDetailsByPlanId({})
    setPlansError('')
    setDetailsError('')
    setGenerationError('')
    setSuccess('')
    if (selectedEmployeeId === null) {
      setPlansLoading(false)
      return () => { current = false }
    }

    setPlansLoading(true)
    getEmployeePlans(selectedEmployeeId)
      .then((result) => {
        if (!current) return
        setPlans(result)
        setSelectedPlanId(result[0]?.id ?? null)
      })
      .catch((error: unknown) => {
        if (current) setPlansError(requestError(error, 'Could not load this employee’s plans.'))
      })
      .finally(() => {
        if (current) setPlansLoading(false)
      })

    return () => { current = false }
  }, [selectedEmployeeId, planRetry])

  useEffect(() => {
    let current = true
    setDetailsError('')
    if (selectedPlanId === null || detailsByPlanId[selectedPlanId]) {
      setDetailsLoading(false)
      return () => { current = false }
    }

    setDetailsLoading(true)
    setDetailsError('')
    getPlanDetails(selectedPlanId)
      .then((result) => {
        if (current) {
          setDetailsByPlanId((existing) => ({ ...existing, [result.id]: result }))
        }
      })
      .catch((error: unknown) => {
        if (current) setDetailsError(requestError(error, 'Could not load this plan’s tasks.'))
      })
      .finally(() => {
        if (current) setDetailsLoading(false)
      })

    return () => { current = false }
  }, [selectedPlanId, detailRetry, detailsByPlanId])

  async function handleGenerate() {
    if (selectedEmployeeId === null || generating) return
    const employeeId = selectedEmployeeId
    setGenerating(true)
    setGenerationError('')
    setSuccess('')
    try {
      const generated = await generateEmployeePlan(employeeId)
      if (selectedEmployeeIdRef.current !== employeeId) return
      setPlans((existing) => (
        existing.some((plan) => plan.id === generated.id)
          ? existing
          : [...existing, {
              id: generated.id,
              employee_id: generated.employee_id,
              template_id: generated.template_id,
              title: generated.title,
              created_at: generated.created_at,
            }].sort((left, right) => left.id - right.id)
      ))
      setDetailsByPlanId((existing) => ({ ...existing, [generated.id]: generated }))
      setSelectedPlanId(generated.id)
      setSuccess('The onboarding plan was generated and saved for this employee.')
    } catch (error: unknown) {
      setGenerationError(requestError(error, 'Could not generate the onboarding plan. Please try again.'))
    } finally {
      setGenerating(false)
    }
  }

  return (
    <section className="mx-auto w-full max-w-5xl space-y-6 overflow-y-auto pb-8" aria-labelledby="plan-management-title">
      <header>
        <h1 id="plan-management-title" className="text-2xl font-semibold text-[#F1F3F8]">Onboarding Plans</h1>
        <p className="mt-1 text-sm text-[#A7ADBB]">Review existing plans or generate and save a role-specific plan for an employee.</p>
      </header>

      {employeesError && <div role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200"><p>{employeesError}</p><button type="button" onClick={() => setEmployeeRetry((attempt) => attempt + 1)} className="mt-2 font-medium underline">Retry</button></div>}

      <section className="space-y-4 rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-label="Select employee">
        <div>
          <label htmlFor="plan-employee" className="mb-1.5 block text-sm text-[#A7ADBB]">Employee</label>
          {employeesLoading ? (
            <p role="status" className="py-2 text-sm text-[#A7ADBB]">Loading employees...</p>
          ) : employees.length === 0 ? (
            <p className="text-sm text-[#A7ADBB]">No employees are available. Create an employee record first.</p>
          ) : (
            <select id="plan-employee" value={selectedEmployeeId ?? ''} onChange={(event) => setSelectedEmployeeId(Number(event.target.value))} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400">
              {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name} — {employee.department} · {employee.role}</option>)}
            </select>
          )}
        </div>

        {selectedEmployee && <dl className="grid gap-3 rounded-lg border border-[#353943] bg-[#17191F] p-4 text-sm sm:grid-cols-3">
          <div><dt className="text-xs text-[#858C9A]">Name</dt><dd className="mt-1 text-[#F1F3F8]">{selectedEmployee.name}</dd></div>
          <div><dt className="text-xs text-[#858C9A]">Department</dt><dd className="mt-1 text-[#D4D8E1]">{selectedEmployee.department}</dd></div>
          <div><dt className="text-xs text-[#858C9A]">Role</dt><dd className="mt-1 text-[#D4D8E1]">{selectedEmployee.role}</dd></div>
          <div className="sm:col-span-3"><dt className="text-xs text-[#858C9A]">Selected onboarding template</dt><dd className="mt-1 text-[#D4D8E1]">{selectedEmployee.onboarding_template?.name ?? 'No template selected'}</dd></div>
        </dl>}

        {selectedEmployee && !selectedEmployee.onboarding_template && <div className="rounded-lg border border-amber-400/20 bg-amber-950/20 p-3 text-sm text-amber-100">
          <p>Select an active template before generating a plan.</p>
          <button type="button" onClick={() => navigate('/admin/employee-management')} className="mt-2 font-medium underline underline-offset-2">Choose a template in Employee Management</button>
        </div>}

        {selectedEmployee && templateAlreadyAssigned && <p className="rounded-lg border border-amber-400/20 bg-amber-950/20 p-3 text-sm text-amber-100">
          This employee already has a plan from the selected template. Choose a different template before generating another plan.
        </p>}

        <div>
          <button type="button" onClick={() => void handleGenerate()} disabled={!selectedEmployee || !selectedEmployee.onboarding_template || templateAlreadyAssigned || generating || employeesLoading} className="rounded-lg bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60">
            {generating ? 'Generating and saving...' : 'Generate onboarding plan'}
          </button>
          <p className="mt-2 text-xs text-[#858C9A]">Generation saves the plan and tasks immediately. Each employee can receive a given template only once.</p>
        </div>
      </section>

      {generationError && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">{generationError}</p>}
      {success && <p role="status" className="rounded-lg border border-emerald-400/20 bg-emerald-950/20 p-3 text-sm text-emerald-200">{success}</p>}

      <section className="grid min-w-0 gap-5 lg:grid-cols-[minmax(15rem,0.8fr)_minmax(0,1.4fr)]" aria-label="Employee onboarding plans">
        <div className="min-w-0 rounded-xl border border-[#353943] bg-[#20232B] p-5">
          <h2 className="font-semibold text-[#F1F3F8]">Existing plans</h2>
          {plansLoading ? <p role="status" className="py-5 text-sm text-[#A7ADBB]">Loading plans...</p> : plansError ? <div role="alert" className="py-4 text-sm text-rose-200"><p>{plansError}</p><button type="button" onClick={() => setPlanRetry((attempt) => attempt + 1)} className="mt-2 underline">Retry</button></div> : plans.length === 0 ? <p className="py-5 text-sm text-[#A7ADBB]">No plans exist for this employee yet.</p> : (
            <ul className="mt-3 space-y-2">
              {plans.map((plan) => <li key={plan.id}>
                <button type="button" onClick={() => setSelectedPlanId(plan.id)} aria-pressed={selectedPlanId === plan.id} className={`w-full rounded-lg border p-3 text-left transition ${selectedPlanId === plan.id ? 'border-indigo-400/50 bg-indigo-500/10' : 'border-[#353943] bg-[#17191F] hover:border-[#4A5060]'}`}>
                  <span className="block break-words text-sm font-medium text-[#F1F3F8]">{plan.title}</span>
                  <span className="mt-1 block text-xs text-[#858C9A]">Created {new Date(plan.created_at).toLocaleDateString()}</span>
                </button>
              </li>)}
            </ul>
          )}
        </div>

        <div className="min-w-0 rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-live="polite">
          <h2 className="font-semibold text-[#F1F3F8]">Plan details</h2>
          {detailsLoading ? <p role="status" className="py-5 text-sm text-[#A7ADBB]">Loading plan tasks...</p> : detailsError ? <div role="alert" className="py-4 text-sm text-rose-200"><p>{detailsError}</p><button type="button" onClick={() => setDetailRetry((attempt) => attempt + 1)} className="mt-2 underline">Retry</button></div> : planDetails && selectedPlan ? (
            <>
              <div className="mt-3 border-b border-[#353943] pb-4">
                <h3 className="break-words text-lg font-medium text-[#F1F3F8]">{planDetails.title}</h3>
                <p className="mt-1 text-xs text-[#858C9A]">{selectedEmployee?.name} · Created {new Date(planDetails.created_at).toLocaleString()}</p>
              </div>
              {tasks.length === 0 ? <p className="py-5 text-sm text-[#A7ADBB]">This plan has no tasks.</p> : <ol className="mt-4 space-y-3">
                {tasks.map((task) => {
                  const prerequisiteTitle = task.depends_on_task_id === null ? null : taskTitles.get(task.depends_on_task_id)
                  return <li key={task.id} className="rounded-lg border border-[#353943] bg-[#17191F] p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0"><p className="text-xs font-medium uppercase tracking-wide text-[#858C9A]">Task {task.position}</p><h4 className="mt-1 break-words font-medium text-[#F1F3F8]">{task.title}</h4></div>
                      <span className={`rounded-full px-2.5 py-1 text-xs ${task.status === 'completed' ? 'bg-emerald-400/10 text-emerald-300' : 'bg-amber-400/10 text-amber-200'}`}>{task.status === 'completed' ? 'Completed' : 'Pending'}</span>
                    </div>
                    {task.description && <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-[#A7ADBB]">{task.description}</p>}
                    {task.depends_on_task_id !== null && <p className="mt-3 text-xs text-[#A7ADBB]">Depends on: <span className="text-[#D4D8E1]">{prerequisiteTitle ?? `Task #${task.depends_on_task_id} (not found in this plan)`}</span></p>}
                  </li>
                })}
              </ol>}
            </>
          ) : plans.length > 0 && selectedPlanId !== null ? <p className="py-5 text-sm text-[#A7ADBB]">Select a plan to inspect its tasks.</p> : <p className="py-5 text-sm text-[#A7ADBB]">Select an employee with an existing plan, or generate a new plan.</p>}
        </div>
      </section>
    </section>
  )
}
