import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { EmployeeSelector } from '../../components/dashboard/EmployeeSelector'
import { getEmployees } from '../../services/employeeApi'
import { getEmployeePlans, getPlanDetails } from '../../services/onboardingPlanApi'
import { completeTask as completeTaskRequest, getNextTask } from '../../services/taskApi'
import { NextTask } from '../../components/dashboard/NextTask'
import type { Employee } from '../../types/employee'
import type { NextTaskResponse, OnboardingPlan, OnboardingPlanDetail } from '../../types/onboardingPlan'
import { PlanSelector } from '../../components/dashboard/PlanSelector'
import { ProgressOverview } from '../../components/dashboard/ProgressOverview'
import { TaskList } from '../../components/dashboard/TaskList'
import { getTaskCompletionErrorMessage } from '../../utils/apiErrors'

export type OverviewView = 'employees' | 'employeeOverview' | 'planDetails'

type AdminOverviewProps = {
  active: boolean
  view: OverviewView
  onViewChange: (view: OverviewView) => void
}

export default function AdminOverview({ active, view, onViewChange }: AdminOverviewProps) {
  const [employees, setEmployees] = useState<Employee[]>([])
  const [selectedEmployeeId, setSelectedEmployeeId] = useState<number | null>(null)
  const [employeesLoading, setEmployeesLoading] = useState(true)
  const [employeesError, setEmployeesError] = useState<string | null>(null)
  const [employeeLoadAttempt, setEmployeeLoadAttempt] = useState(0)
  const [plans, setPlans] = useState<OnboardingPlan[]>([])
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null)
  const [plansLoading, setPlansLoading] = useState(true)
  const [plansError, setPlansError] = useState<string | null>(null)
  const [planLoadAttempt, setPlanLoadAttempt] = useState(0)
  const [plansLoadedForEmployee, setPlansLoadedForEmployee] = useState<number | null>(null)
  const [planDetails, setPlanDetails] = useState<OnboardingPlanDetail | null>(null)
  const [planDetailsLoading, setPlanDetailsLoading] = useState(false)
  const [planDetailsError, setPlanDetailsError] = useState<string | null>(null)
  const [planDetailsLoadAttempt, setPlanDetailsLoadAttempt] = useState(0)
  const [planDetailsLoadedForId, setPlanDetailsLoadedForId] = useState<number | null>(null)
  const [nextTaskResponse, setNextTaskResponse] = useState<NextTaskResponse | null>(null)
  const [nextTaskLoading, setNextTaskLoading] = useState(false)
  const [nextTaskError, setNextTaskError] = useState<string | null>(null)
  const [nextTaskLoadAttempt, setNextTaskLoadAttempt] = useState(0)
  const [nextTaskLoadedForPlanId, setNextTaskLoadedForPlanId] = useState<number | null>(null)
  const [completingTaskIds, setCompletingTaskIds] = useState<Set<number>>(() => new Set())
  const [completionErrors, setCompletionErrors] = useState<Record<number, string>>({})
  const completionRequestsInProgress = useRef(new Set<number>())
  const selectedPlanIdRef = useRef<number | null>(selectedPlanId)
  const selectedEmployee = employees.find((employee) => employee.id === selectedEmployeeId) ?? null

  useEffect(() => {
    if (selectedEmployeeId === null) return

    let isCurrentRequest = true
    getEmployeePlans(selectedEmployeeId)
      .then((result) => {
        if (!isCurrentRequest) return
        setPlans(result)
        setPlansLoadedForEmployee(selectedEmployeeId)
        const firstPlan = result[0] ?? null
        selectedPlanIdRef.current = firstPlan?.id ?? null
        setSelectedPlanId(firstPlan?.id ?? null)
        setPlanDetails(null)
        setPlanDetailsLoadedForId(null)
        setPlanDetailsError(null)
        setPlanDetailsLoading(firstPlan !== null)
        setNextTaskResponse(null)
        setNextTaskError(null)
        setNextTaskLoadedForPlanId(null)
        setNextTaskLoading(firstPlan !== null)
      })
      .catch(() => {
        if (isCurrentRequest) {
          setPlansError('We could not load this employee’s onboarding plans. Please try again.')
        }
      })
      .finally(() => {
        if (isCurrentRequest) setPlansLoading(false)
      })

    return () => {
      isCurrentRequest = false
    }
  }, [selectedEmployeeId, planLoadAttempt])

  useEffect(() => {
    if (selectedPlanId === null) return

    let isCurrentRequest = true
    getPlanDetails(selectedPlanId)
      .then((result) => {
        if (!isCurrentRequest) return
        setPlanDetails(result)
        setPlanDetailsLoadedForId(selectedPlanId)
      })
      .catch(() => {
        if (isCurrentRequest) {
          setPlanDetailsError('We could not load this plan’s details. Please try again.')
        }
      })
      .finally(() => {
        if (isCurrentRequest) setPlanDetailsLoading(false)
      })

    return () => {
      isCurrentRequest = false
    }
  }, [selectedPlanId, planDetailsLoadAttempt])

  useEffect(() => {
    if (selectedPlanId === null) return

    let isCurrentRequest = true
    getNextTask(selectedPlanId)
      .then((result) => {
        if (!isCurrentRequest) return
        setNextTaskResponse(result)
        setNextTaskLoadedForPlanId(selectedPlanId)
      })
      .catch(() => {
        if (isCurrentRequest) {
          setNextTaskError('We could not load the next task. Please try again.')
        }
      })
      .finally(() => {
        if (isCurrentRequest) setNextTaskLoading(false)
      })

    return () => {
      isCurrentRequest = false
    }
  }, [selectedPlanId, nextTaskLoadAttempt])

  const applyEmployees = useEffectEvent((result: Employee[]) => {
    setEmployees(result)
    setEmployeesError(null)
    if (!result.some((employee) => employee.id === selectedEmployeeId)) {
      selectEmployee(result[0]?.id ?? null)
    }
  })

  useEffect(() => {
    if (!active) return

    let isCurrentRequest = true

    getEmployees()
      .then((result) => {
        if (!isCurrentRequest) return
        applyEmployees(result)
      })
      .catch(() => {
        if (isCurrentRequest) {
          setEmployeesError('We could not load employees. Check that the service is available, then try again.')
        }
      })
      .finally(() => {
        if (isCurrentRequest) setEmployeesLoading(false)
      })

    return () => {
      isCurrentRequest = false
    }
  }, [active, employeeLoadAttempt])

  function retryEmployeeLoad() {
    setEmployeesLoading(true)
    setEmployeesError(null)
    setEmployeeLoadAttempt((attempt) => attempt + 1)
  }

  function selectEmployee(employeeId: number | null) {
    if (employeeId === selectedEmployeeId) return
    setSelectedEmployeeId(employeeId)
    setPlans([])
    selectedPlanIdRef.current = null
    setSelectedPlanId(null)
    setPlansLoading(true)
    setPlansError(null)
    setPlansLoadedForEmployee(null)
    setPlanDetails(null)
    setPlanDetailsLoading(false)
    setPlanDetailsError(null)
    setPlanDetailsLoadedForId(null)
    setNextTaskResponse(null)
    setNextTaskLoading(false)
    setNextTaskError(null)
    setNextTaskLoadedForPlanId(null)
  }

  function retryPlanLoad() {
    if (selectedEmployeeId === null) return
    setPlansLoading(true)
    setPlansError(null)
    setPlansLoadedForEmployee(null)
    setPlans([])
    selectedPlanIdRef.current = null
    setSelectedPlanId(null)
    setPlanDetails(null)
    setPlanDetailsLoadedForId(null)
    setNextTaskResponse(null)
    setNextTaskLoading(false)
    setNextTaskError(null)
    setNextTaskLoadedForPlanId(null)
    setPlanLoadAttempt((attempt) => attempt + 1)
  }

  function selectPlan(planId: number) {
    if (planId === selectedPlanId) return
    selectedPlanIdRef.current = planId
    setSelectedPlanId(planId)
    setPlanDetails(null)
    setPlanDetailsLoadedForId(null)
    setPlanDetailsLoading(true)
    setPlanDetailsError(null)
    setCompletionErrors({})
    setNextTaskResponse(null)
    setNextTaskLoading(true)
    setNextTaskError(null)
    setNextTaskLoadedForPlanId(null)
  }

  function retryPlanDetails() {
    if (selectedPlanId === null) return
    setPlanDetailsLoading(true)
    setPlanDetailsError(null)
    setPlanDetailsLoadAttempt((attempt) => attempt + 1)
  }

  function retryNextTask() {
    if (selectedPlanId === null) return
    setNextTaskLoading(true)
    setNextTaskError(null)
    setNextTaskResponse(null)
    setNextTaskLoadedForPlanId(null)
    setNextTaskLoadAttempt((attempt) => attempt + 1)
  }

  function refreshNextTask(planId: number) {
    if (selectedPlanIdRef.current !== planId) return
    setNextTaskLoading(true)
    setNextTaskError(null)
    setNextTaskResponse(null)
    setNextTaskLoadedForPlanId(null)
    setNextTaskLoadAttempt((attempt) => attempt + 1)
  }

  async function handleCompleteTask(taskId: number) {
    const requestPlanId = selectedPlanIdRef.current
    if (
      requestPlanId === null
      || completionRequestsInProgress.current.has(taskId)
      || planDetails?.id !== requestPlanId
      || !planDetails.tasks.some((task) => task.id === taskId && task.status === 'pending')
    ) {
      return
    }

    completionRequestsInProgress.current.add(taskId)
    setCompletingTaskIds((current) => new Set(current).add(taskId))
    setCompletionErrors((current) => {
      const next = { ...current }
      delete next[taskId]
      return next
    })

    try {
      const updatedTask = await completeTaskRequest(taskId)
      if (selectedPlanIdRef.current !== requestPlanId || updatedTask.plan_id !== requestPlanId) return

      setPlanDetails((current) => current?.id === requestPlanId
        ? {
            ...current,
            tasks: current.tasks.map((task) => task.id === updatedTask.id ? updatedTask : task),
          }
        : current)
      refreshNextTask(requestPlanId)
    } catch (completionError) {
      if (selectedPlanIdRef.current === requestPlanId) {
        setCompletionErrors((current) => ({ ...current, [taskId]: getTaskCompletionErrorMessage(completionError) }))
      }
    } finally {
      completionRequestsInProgress.current.delete(taskId)
      setCompletingTaskIds((current) => {
        if (!current.has(taskId)) return current
        const next = new Set(current)
        next.delete(taskId)
        return next
      })
    }
  }

  if (!active) return null

  return view === 'employees' ? (
    <section aria-labelledby="employees-title" className="scrollbar-hidden mx-auto flex h-full min-h-0 w-full max-w-4xl flex-col overflow-y-auto">
      <div className="mb-6 shrink-0">
        <h1 id="employees-title" className="text-2xl font-semibold tracking-tight text-[#F1F3F8]">Employees</h1>
        <p className="mt-1 text-sm text-[#A7ADBB]">Select an employee to view their onboarding overview.</p>
      </div>

      {employeesLoading ? (
        <div className="flex flex-1 items-center justify-center text-sm text-[#A7ADBB]" role="status">Loading employees…</div>
      ) : employeesError ? (
        <div className="m-auto max-w-md rounded-xl border border-rose-400/30 bg-rose-950/30 p-5 text-center" role="alert">
          <p className="text-sm leading-6 text-rose-200">{employeesError}</p>
          <button type="button" onClick={retryEmployeeLoad} className="mt-3 rounded-lg bg-[#353943] px-3 py-2 text-sm font-medium text-white hover:bg-[#414754] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">Try again</button>
        </div>
      ) : (
        <div className="grid min-h-0 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,0.8fr)]">
          <EmployeeSelector
            employees={employees}
            selectedEmployeeId={selectedEmployeeId}
            onSelectEmployee={selectEmployee}
          />
          <section className="h-fit rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-label="Selected employee">
            {selectedEmployee ? (
              <>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="break-words text-lg font-semibold text-[#F1F3F8]">{selectedEmployee.name}</p>
                    <p className="mt-1 break-all text-sm text-[#A7ADBB]">{selectedEmployee.email}</p>
                  </div>
                  <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-medium ${selectedEmployee.is_active ? 'bg-emerald-400/10 text-emerald-300' : 'bg-[#3A3F4A] text-[#A7ADBB]'}`}>
                    {selectedEmployee.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>
                <dl className="mt-6 grid grid-cols-2 gap-4 text-sm">
                  <div><dt className="text-xs text-[#858C9A]">Role</dt><dd className="mt-1 break-words text-[#D4D8E1]">{selectedEmployee.role}</dd></div>
                  <div><dt className="text-xs text-[#858C9A]">Department</dt><dd className="mt-1 break-words text-[#D4D8E1]">{selectedEmployee.department}</dd></div>
                </dl>
                <button type="button" onClick={() => onViewChange('employeeOverview')} className="mt-6 rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">
                  Open overview
                </button>
              </>
            ) : (
              <p className="text-sm text-[#A7ADBB]">Select an employee to see their profile.</p>
            )}
          </section>
        </div>
      )}
    </section>
  ) : view === 'employeeOverview' ? (
    <section aria-labelledby="employee-overview-title" className="scrollbar-hidden mx-auto flex h-full min-h-0 w-full max-w-4xl flex-col overflow-y-auto">
      <button type="button" onClick={() => onViewChange('employees')} className="mb-5 w-fit text-sm text-[#A7ADBB] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">← Employees</button>
      {selectedEmployee ? (
        <>
          <header className="mb-6">
            <p className="text-sm text-[#A7ADBB]">Employee overview</p>
            <h1 id="employee-overview-title" className="mt-1 text-2xl font-semibold tracking-tight text-[#F1F3F8]">{selectedEmployee.name}</h1>
            <p className="mt-2 text-sm text-[#A7ADBB]">{selectedEmployee.role} · {selectedEmployee.department} · {selectedEmployee.email}</p>
          </header>

          {plansLoading ? (
            <p className="py-8 text-sm text-[#A7ADBB]" role="status">Loading onboarding plans…</p>
          ) : plansError ? (
            <div className="max-w-lg rounded-xl border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200" role="alert">
              <p>{plansError}</p>
              <button type="button" onClick={retryPlanLoad} className="mt-3 rounded-lg bg-[#353943] px-3 py-2 font-medium text-white hover:bg-[#414754]">Try again</button>
            </div>
          ) : plansLoadedForEmployee === selectedEmployeeId && plans.length === 0 ? (
            <p className="rounded-xl border border-[#353943] bg-[#20232B] p-5 text-sm text-[#A7ADBB]">This employee does not have an onboarding plan yet.</p>
          ) : (
            <div className="space-y-6">
              <div className="grid gap-6 lg:grid-cols-[minmax(16rem,0.8fr)_minmax(0,1.2fr)]">
              <section aria-labelledby="overview-plan-title">
                <h2 id="overview-plan-title" className="mb-3 text-xs font-semibold uppercase tracking-wide text-[#858C9A]">Onboarding plan</h2>
                <PlanSelector plans={plans} selectedPlanId={selectedPlanId} onSelectPlan={selectPlan} />
              </section>

              <section className="min-w-0">
                <h2 className="mb-3 text-xs font-semibold uppercase tracking-wide text-[#858C9A]">Selected plan overview</h2>
                {planDetailsLoading ? (
                  <p className="py-6 text-sm text-[#A7ADBB]" role="status">Loading plan details…</p>
                ) : planDetailsError ? (
                  <div className="rounded-xl border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200" role="alert">
                    <p>{planDetailsError}</p>
                    <button type="button" onClick={retryPlanDetails} className="mt-3 rounded-lg bg-[#353943] px-3 py-2 font-medium text-white hover:bg-[#414754]">Try again</button>
                  </div>
                ) : planDetails && planDetailsLoadedForId === selectedPlanId ? (
                  <div className="space-y-4">
                    <div>
                      <h3 className="break-words text-lg font-semibold text-[#F1F3F8]">{planDetails.title}</h3>
                      <p className="mt-1 text-sm text-[#858C9A]">Created {new Date(planDetails.created_at).toLocaleDateString(undefined, { dateStyle: 'medium' })}</p>
                    </div>
                    <ProgressOverview tasks={planDetails.tasks} />
                    <button type="button" onClick={() => onViewChange('planDetails')} className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">
                      Open onboarding plan
                    </button>
                  </div>
                ) : (
                  <p className="py-6 text-sm text-[#A7ADBB]">Select a plan to see its progress.</p>
                )}
              </section>
              </div>
              {selectedPlanId !== null && (
                <NextTask
                  task={nextTaskLoadedForPlanId === selectedPlanId ? nextTaskResponse?.task ?? null : null}
                  isLoading={nextTaskLoading}
                  error={nextTaskError}
                  onRetry={retryNextTask}
                  onOpenPlan={() => onViewChange('planDetails')}
                />
              )}
            </div>
          )}
        </>
      ) : (
        <div className="rounded-xl border border-[#353943] bg-[#20232B] p-5 text-sm text-[#A7ADBB]">
          <p>Select an employee to continue.</p>
          <button type="button" onClick={() => onViewChange('employees')} className="mt-3 text-indigo-300 hover:text-indigo-200">Browse employees</button>
        </div>
      )}
    </section>
  ) : (
    <section aria-labelledby="plan-details-title" className="scrollbar-hidden mx-auto flex h-full min-h-0 w-full max-w-4xl flex-col overflow-y-auto">
      <button type="button" onClick={() => onViewChange('employeeOverview')} className="mb-5 w-fit text-sm text-[#A7ADBB] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">← Employee overview</button>
      {selectedEmployee && planDetails && planDetailsLoadedForId === selectedPlanId ? (
        <>
          <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="text-sm text-[#A7ADBB]">{selectedEmployee.name} · {selectedEmployee.role}</p>
              <h1 id="plan-details-title" className="mt-1 break-words text-2xl font-semibold tracking-tight text-[#F1F3F8]">{planDetails.title}</h1>
            </div>
            <p className="text-sm text-[#858C9A]">{selectedEmployee.department}</p>
          </header>
          <div className="mb-6">
            <ProgressOverview tasks={planDetails.tasks} />
          </div>
          <section aria-labelledby="plan-task-list-title" className="min-w-0">
            <h2 id="plan-task-list-title" className="mb-3 text-xs font-semibold uppercase tracking-wide text-[#858C9A]">Onboarding tasks</h2>
            <TaskList
              tasks={planDetails.tasks}
              completingTaskIds={completingTaskIds}
              completionErrors={completionErrors}
              onCompleteTask={(taskId) => { void handleCompleteTask(taskId) }}
            />
          </section>
        </>
      ) : !selectedEmployee ? (
        <div className="rounded-xl border border-[#353943] bg-[#20232B] p-5 text-sm text-[#A7ADBB]">
          <p>Select an employee before opening an onboarding plan.</p>
          <button type="button" onClick={() => onViewChange('employees')} className="mt-3 text-indigo-300 hover:text-indigo-200">Browse employees</button>
        </div>
      ) : plansLoading || planDetailsLoading ? (
        <p className="py-8 text-sm text-[#A7ADBB]" role="status">Loading plan details…</p>
      ) : planDetailsError ? (
        <div className="max-w-lg rounded-xl border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200" role="alert">
          <p>{planDetailsError}</p>
          <button type="button" onClick={retryPlanDetails} className="mt-3 rounded-lg bg-[#353943] px-3 py-2 font-medium text-white hover:bg-[#414754]">Try again</button>
        </div>
      ) : plansError ? (
        <div className="max-w-lg rounded-xl border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200" role="alert">
          <p>{plansError}</p>
          <button type="button" onClick={retryPlanLoad} className="mt-3 rounded-lg bg-[#353943] px-3 py-2 font-medium text-white hover:bg-[#414754]">Try again</button>
        </div>
      ) : plansLoadedForEmployee === selectedEmployeeId && plans.length === 0 ? (
        <p className="rounded-xl border border-[#353943] bg-[#20232B] p-5 text-sm text-[#A7ADBB]">This employee does not have an onboarding plan yet.</p>
      ) : (
        <p className="text-sm text-[#A7ADBB]">Choose a plan from the employee overview to open its details.</p>
      )}
    </section>
  )
}
