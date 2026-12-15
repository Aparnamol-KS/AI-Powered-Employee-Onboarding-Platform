import axios from 'axios'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  approveAIPlanDraft,
  generateAIPlanDraft,
  generateEmployeePlan,
  getEmployeePlans,
  getPlanDetails,
} from '../../services/onboardingPlanApi'
import { getEmployees } from '../../services/employeeApi'
import type { Employee } from '../../types/employee'
import type {
  AIGeneratedPlanDraft,
  AIGeneratedPlanTaskDraft,
  ApproveAIGeneratedPlanDraftRequest,
  OnboardingPlan,
  OnboardingPlanDetail,
  Task,
} from '../../types/onboardingPlan'

type EditableAIDraft = AIGeneratedPlanDraft & { approval_id: string }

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

function reindexDraftTasks(tasks: AIGeneratedPlanTaskDraft[]): AIGeneratedPlanTaskDraft[] {
  return tasks.map((task, index) => ({ ...task, position: index + 1 }))
}

function validateDraft(draft: EditableAIDraft): string[] {
  const errors: string[] = []
  if (!draft.title.trim() || draft.title.trim().length > 200) {
    errors.push('Enter a plan title between 1 and 200 characters.')
  }
  if (draft.tasks.length < 1 || draft.tasks.length > 30) {
    errors.push('A plan must contain between 1 and 30 tasks.')
  }

  const seenKeys = new Set<string>()
  draft.tasks.forEach((task, index) => {
    const normalizedKey = task.key.trim().toLowerCase()
    if (seenKeys.has(normalizedKey)) errors.push(`Task ${index + 1} has a duplicate key.`)
    if (!task.title.trim() || task.title.trim().length > 200) {
      errors.push(`Task ${index + 1} needs a title of 1 to 200 characters.`)
    }
    if (!task.description.trim() || task.description.trim().length > 2000) {
      errors.push(`Task ${index + 1} needs a description of 1 to 2000 characters.`)
    }
    if (task.position !== index + 1) errors.push('Task positions must be consecutive.')
    if (task.depends_on !== null && !seenKeys.has(task.depends_on)) {
      errors.push(`Task ${index + 1} depends on a task that is not earlier in the list.`)
    }
    seenKeys.add(normalizedKey)
  })
  return [...new Set(errors)]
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
  const [generatingAI, setGeneratingAI] = useState(false)
  const [aiDraft, setAIDraft] = useState<EditableAIDraft | null>(null)
  const [approvalError, setApprovalError] = useState('')
  const [approving, setApproving] = useState(false)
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

    async function initializeEmployees() {
      try {
        const result = await getEmployees()

        if (!current) return

        setEmployees(result)
        setPlansLoading(true)
        setSelectedEmployeeId((selectedId) => (
          selectedId !== null && result.some((employee) => employee.id === selectedId)
            ? selectedId
            : result[0]?.id ?? null
        ))
      } catch (error: unknown) {
        if (current) {
          setEmployeesError(
            requestError(error, 'Could not load employees. Please try again.'),
          )
        }
      } finally {
        if (current) {
          setEmployeesLoading(false)
        }
      }
    }

    void initializeEmployees()

    return () => {
      current = false
    }
  }, [employeeRetry])

  useEffect(() => {
    let current = true

    if (selectedEmployeeId === null) {
      return () => {
        current = false
      }
    }

    const employeeId = selectedEmployeeId

    async function initializePlans() {
      try {
        const result = await getEmployeePlans(employeeId)

        if (!current) return

        setPlans(result)
        setSelectedPlanId(result[0]?.id ?? null)
      } catch (error: unknown) {
        if (current) {
          setPlansError(
            requestError(error, 'Could not load this employee’s plans.'),
          )
        }
      } finally {
        if (current) {
          setPlansLoading(false)
        }
      }
    }

    void initializePlans()

    return () => {
      current = false
    }
  }, [selectedEmployeeId, planRetry])

  useEffect(() => {
    let current = true

    if (selectedPlanId === null || detailsByPlanId[selectedPlanId]) {
      return () => {
        current = false
      }
    }
    const planId = selectedPlanId
    async function initializeDetails() {
      try {
        const result = await getPlanDetails(planId)

        if (current) {
          setDetailsByPlanId((existing) => ({
            ...existing,
            [result.id]: result,
          }))
        }
      } catch (error: unknown) {
        if (current) {
          setDetailsError(
            requestError(error, 'Could not load this plan’s tasks.'),
          )
        }
      } finally {
        if (current) {
          setDetailsLoading(false)
        }
      }
    }

    void initializeDetails()

    return () => {
      current = false
    }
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

  async function handleGenerateAIDraft() {
    if (selectedEmployeeId === null || generatingAI) return
    const employeeId = selectedEmployeeId
    setGeneratingAI(true)
    setAIDraft(null)
    setApprovalError('')
    setGenerationError('')
    setSuccess('')
    try {
      const generated = await generateAIPlanDraft(employeeId)
      if (selectedEmployeeIdRef.current !== employeeId) return
      setAIDraft({ ...generated, approval_id: crypto.randomUUID() })
    } catch (error: unknown) {
      if (selectedEmployeeIdRef.current === employeeId) {
        setGenerationError(requestError(error, 'Could not generate an AI plan draft. Please try again.'))
      }
    } finally {
      setGeneratingAI(false)
    }
  }

  function updateDraftTasks(tasks: AIGeneratedPlanTaskDraft[]) {
    setAIDraft((current) => current
      ? { ...current, tasks: reindexDraftTasks(tasks) }
      : null)
    setApprovalError('')
  }

  function updateDraftTask(
    taskKey: string,
    changes: Partial<AIGeneratedPlanTaskDraft>,
  ) {
    if (!aiDraft) return
    updateDraftTasks(aiDraft.tasks.map((task) => (
      task.key === taskKey ? { ...task, ...changes } : task
    )))
  }

  function addDraftTask() {
    if (!aiDraft || aiDraft.tasks.length >= 30) return
    const task: AIGeneratedPlanTaskDraft = {
      key: `task-${crypto.randomUUID().replaceAll('-', '')}`,
      title: '',
      description: '',
      position: aiDraft.tasks.length + 1,
      depends_on: null,
    }
    updateDraftTasks([...aiDraft.tasks, task])
  }

  function removeDraftTask(taskKey: string) {
    if (!aiDraft) return
    const target = aiDraft.tasks.find((task) => task.key === taskKey)
    if (!target) return
    const dependents = aiDraft.tasks.filter((task) => task.depends_on === taskKey)
    const dependentText = dependents.length > 0
      ? ` This will also remove the prerequisite link from: ${dependents.map((task) => task.title || task.key).join(', ')}.`
      : ''
    if (!window.confirm(`Remove "${target.title || target.key}"?${dependentText}`)) return

    const remaining = aiDraft.tasks
      .filter((task) => task.key !== taskKey)
      .map((task) => task.depends_on === taskKey ? { ...task, depends_on: null } : task)
    updateDraftTasks(remaining)
  }

  function moveDraftTask(taskKey: string, direction: -1 | 1) {
    if (!aiDraft) return
    const currentIndex = aiDraft.tasks.findIndex((task) => task.key === taskKey)
    const destination = currentIndex + direction
    if (currentIndex < 0 || destination < 0 || destination >= aiDraft.tasks.length) return
    const reordered = [...aiDraft.tasks]
    const [task] = reordered.splice(currentIndex, 1)
    reordered.splice(destination, 0, task)
    // Dependency keys are intentionally kept unchanged. A now-forward
    // dependency is shown as invalid and must be explicitly corrected.
    updateDraftTasks(reordered)
  }

  async function handleApproveAIDraft() {
    if (!aiDraft || selectedEmployeeId === null || approving) return
    const errors = validateDraft(aiDraft)
    if (errors.length > 0) {
      setApprovalError(errors.join(' '))
      return
    }
    const employeeId = selectedEmployeeId
    if (!window.confirm(`Approve and assign "${aiDraft.title.trim()}" to ${selectedEmployee?.name ?? 'this employee'}?`)) return

    const approvalRequest: ApproveAIGeneratedPlanDraftRequest = {
      approval_id: aiDraft.approval_id,
      title: aiDraft.title.trim(),
      tasks: reindexDraftTasks(aiDraft.tasks).map((task) => ({
        ...task,
        title: task.title.trim(),
        description: task.description.trim(),
      })),
    }
    setApproving(true)
    setApprovalError('')
    setSuccess('')
    try {
      const savedPlan = await approveAIPlanDraft(employeeId, approvalRequest)
      if (selectedEmployeeIdRef.current !== employeeId) return
      setPlans((existing) => (
        existing.some((plan) => plan.id === savedPlan.id)
          ? existing
          : [...existing, {
            id: savedPlan.id,
            employee_id: savedPlan.employee_id,
            template_id: savedPlan.template_id,
            title: savedPlan.title,
            created_at: savedPlan.created_at,
          }].sort((left, right) => left.id - right.id)
      ))
      setDetailsByPlanId((existing) => ({ ...existing, [savedPlan.id]: savedPlan }))
      setSelectedPlanId(savedPlan.id)
      setAIDraft(null)
      setSuccess('The approved AI onboarding plan was assigned to this employee.')
      try {
        const refreshedPlans = await getEmployeePlans(employeeId)
        if (selectedEmployeeIdRef.current === employeeId) setPlans(refreshedPlans)
      } catch {
        // Keep the just-saved plan visible from the successful response.
      }
    } catch (error: unknown) {
      if (selectedEmployeeIdRef.current === employeeId) {
        setApprovalError(requestError(error, 'Could not approve the AI plan. Retry with the same draft to safely resolve the result.'))
      }
    } finally {
      setApproving(false)
    }
  }

  return (
    <section className="mx-auto w-full max-w-5xl space-y-6 overflow-y-auto pb-8" aria-labelledby="plan-management-title">
      <header>
        <h1 id="plan-management-title" className="text-2xl font-semibold text-[#F1F3F8]">Onboarding Plans</h1>
        <p className="mt-1 text-sm text-[#A7ADBB]">Review existing plans or generate and save a role-specific plan for an employee.</p>
      </header>

      {employeesError && <div role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200"><p>{employeesError}</p><button type="button" onClick={() => {
        setEmployeesLoading(true)
        setEmployeesError('')
        setEmployeeRetry((attempt) => attempt + 1)
      }} className="mt-2 font-medium underline">Retry</button></div>}

      <section className="space-y-4 rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-label="Select employee">
        <div>
          <label htmlFor="plan-employee" className="mb-1.5 block text-sm text-[#A7ADBB]">Employee</label>
          {employeesLoading ? (
            <p role="status" className="py-2 text-sm text-[#A7ADBB]">Loading employees...</p>
          ) : employees.length === 0 ? (
            <p className="text-sm text-[#A7ADBB]">No employees are available. Create an employee record first.</p>
          ) : (
                <select id="plan-employee" value={selectedEmployeeId ?? ''} onChange={(event) => {
                  setPlans([])
                  setSelectedPlanId(null)
                  setDetailsByPlanId({})
                  setPlansError('')
                  setDetailsError('')
                  setGenerationError('')
                  setAIDraft(null)
                  setApprovalError('')
                  setSuccess('')
                  setPlansLoading(true)

                  setSelectedEmployeeId(Number(event.target.value))
                }} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400">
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
          <p>Select an active template to use template-based generation.</p>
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
        <div className="border-t border-[#353943] pt-4">
          <button type="button" onClick={() => void handleGenerateAIDraft()} disabled={!selectedEmployee || generatingAI || employeesLoading} className="rounded-lg border border-indigo-400/50 px-4 py-2.5 text-sm font-medium text-indigo-200 hover:bg-indigo-400/10 disabled:cursor-not-allowed disabled:opacity-60">
            {generatingAI ? 'Generating AI draft...' : 'Generate AI draft'}
          </button>
          <p className="mt-2 text-xs text-[#858C9A]">AI drafts remain unsaved until you review and approve them.</p>
        </div>
      </section>

      {generationError && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">{generationError}</p>}
      {success && <p role="status" className="rounded-lg border border-emerald-400/20 bg-emerald-950/20 p-3 text-sm text-emerald-200">{success}</p>}
      {approvalError && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">{approvalError}</p>}

      {aiDraft && (
        <section className="space-y-5 rounded-xl border border-indigo-400/30 bg-[#20232B] p-5" aria-labelledby="ai-draft-title">
          <header className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 id="ai-draft-title" className="font-semibold text-[#F1F3F8]">AI-generated draft</h2>
                <span className="rounded-full bg-indigo-400/10 px-2.5 py-1 text-xs text-indigo-200">Not assigned</span>
              </div>
              <p className="mt-1 text-sm text-[#A7ADBB]">Review and edit the proposal. It will not appear in the employee's plans until approval succeeds.</p>
            </div>
            <button type="button" disabled={approving} onClick={() => {
              if (window.confirm('Discard this unapproved AI draft?')) setAIDraft(null)
            }} className="rounded-lg px-3 py-2 text-sm text-[#A7ADBB] hover:bg-[#353943] disabled:opacity-60">Discard draft</button>
          </header>

          <div>
            <label htmlFor="ai-draft-plan-title" className="mb-1.5 block text-sm text-[#A7ADBB]">Plan title</label>
            <input
              id="ai-draft-plan-title"
              maxLength={200}
              value={aiDraft.title}
              onChange={(event) => setAIDraft((current) => current ? { ...current, title: event.target.value } : null)}
              className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400"
            />
          </div>

          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium text-[#F1F3F8]">Tasks ({aiDraft.tasks.length})</h3>
              <button type="button" disabled={aiDraft.tasks.length >= 30 || approving} onClick={addDraftTask} className="rounded-lg border border-[#454B58] px-3 py-2 text-xs text-[#D4D8E1] hover:border-indigo-400/50 disabled:opacity-50">Add task</button>
            </div>
            {aiDraft.tasks.map((task, index) => {
              const dependencyIndex = task.depends_on === null
                ? -1
                : aiDraft.tasks.findIndex((candidate) => candidate.key === task.depends_on)
              const dependencyIsInvalid = task.depends_on !== null && (dependencyIndex < 0 || dependencyIndex >= index)
              const previousTasks = aiDraft.tasks.slice(0, index)
              const dependencyTask = aiDraft.tasks.find((candidate) => candidate.key === task.depends_on)
              return (
                <article key={task.key} className="space-y-3 rounded-lg border border-[#353943] bg-[#17191F] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-medium uppercase tracking-wide text-[#858C9A]">Task {index + 1}</p>
                    <div className="flex gap-1">
                      <button type="button" aria-label={`Move ${task.title || `task ${index + 1}`} up`} disabled={index === 0 || approving} onClick={() => moveDraftTask(task.key, -1)} className="rounded px-2 py-1 text-xs text-[#A7ADBB] hover:bg-[#353943] disabled:opacity-40">Move up</button>
                      <button type="button" aria-label={`Move ${task.title || `task ${index + 1}`} down`} disabled={index === aiDraft.tasks.length - 1 || approving} onClick={() => moveDraftTask(task.key, 1)} className="rounded px-2 py-1 text-xs text-[#A7ADBB] hover:bg-[#353943] disabled:opacity-40">Move down</button>
                      <button type="button" onClick={() => removeDraftTask(task.key)} disabled={approving} className="rounded px-2 py-1 text-xs text-rose-200 hover:bg-rose-950/40 disabled:opacity-40">Remove</button>
                    </div>
                  </div>
                  <div>
                    <label htmlFor={`ai-task-title-${task.key}`} className="mb-1 block text-xs text-[#A7ADBB]">Task title</label>
                    <input id={`ai-task-title-${task.key}`} maxLength={200} value={task.title} onChange={(event) => updateDraftTask(task.key, { title: event.target.value })} className="w-full rounded-lg border border-[#353943] bg-[#20232B] px-3 py-2 text-sm text-white outline-none focus:border-indigo-400" />
                  </div>
                  <div>
                    <label htmlFor={`ai-task-description-${task.key}`} className="mb-1 block text-xs text-[#A7ADBB]">Description</label>
                    <textarea id={`ai-task-description-${task.key}`} maxLength={2000} rows={3} value={task.description} onChange={(event) => updateDraftTask(task.key, { description: event.target.value })} className="w-full rounded-lg border border-[#353943] bg-[#20232B] px-3 py-2 text-sm leading-6 text-white outline-none focus:border-indigo-400" />
                  </div>
                  <div>
                    <label htmlFor={`ai-task-dependency-${task.key}`} className="mb-1 block text-xs text-[#A7ADBB]">Prerequisite</label>
                    <select id={`ai-task-dependency-${task.key}`} value={task.depends_on ?? ''} onChange={(event) => updateDraftTask(task.key, { depends_on: event.target.value || null })} className="w-full rounded-lg border border-[#353943] bg-[#20232B] px-3 py-2 text-sm text-white outline-none focus:border-indigo-400">
                      <option value="">No prerequisite</option>
                      {dependencyIsInvalid && <option value={task.depends_on ?? ''} disabled>{dependencyTask?.title ?? 'Missing task'} — invalid order; choose again</option>}
                      {previousTasks.map((candidate) => <option key={candidate.key} value={candidate.key}>{candidate.title || candidate.key}</option>)}
                    </select>
                    {dependencyIsInvalid && <p role="alert" className="mt-1 text-xs text-amber-200">This dependency points to a task that is not earlier in the current order. Choose a valid prerequisite before approval.</p>}
                  </div>
                </article>
              )
            })}
          </div>

          {aiDraft.sources.length > 0 && (
            <section className="rounded-lg border border-[#353943] bg-[#17191F] p-4" aria-labelledby="ai-draft-sources-title">
              <h3 id="ai-draft-sources-title" className="text-sm font-medium text-[#F1F3F8]">Company-document sources cited</h3>
              <ul className="mt-2 space-y-2">
                {aiDraft.sources.map((source) => (
                  <li key={source.source_id} className="text-sm text-[#D4D8E1]">
                    <span className="font-medium">{source.document_name}</span>
                    <span className="ml-2 text-xs text-[#858C9A]">
                      {source.page_number === null ? 'Document' : `Page ${source.page_number}`} · chunk {source.chunk_index} · {source.source_id}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-[#858C9A]">These are sources cited by the generator for review; they are not saved with the approved plan.</p>
            </section>
          )}

          {validateDraft(aiDraft).length > 0 && <ul className="space-y-1 text-sm text-amber-200" aria-label="Draft validation issues">
            {validateDraft(aiDraft).map((issue) => <li key={issue}>{issue}</li>)}
          </ul>}

          <div className="flex flex-wrap justify-end gap-2 border-t border-[#353943] pt-4">
            <button type="button" onClick={() => {
              if (window.confirm('Discard this unapproved AI draft?')) setAIDraft(null)
            }} disabled={approving} className="rounded-lg px-4 py-2 text-sm text-[#A7ADBB] hover:bg-[#353943] disabled:opacity-50">Discard</button>
            <button type="button" onClick={() => void handleApproveAIDraft()} disabled={approving || validateDraft(aiDraft).length > 0} className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-50">
              {approving ? 'Approving...' : 'Approve and assign'}
            </button>
          </div>
        </section>
      )}

      <section className="grid min-w-0 gap-5 lg:grid-cols-[minmax(15rem,0.8fr)_minmax(0,1.4fr)]" aria-label="Employee onboarding plans">
        <div className="min-w-0 rounded-xl border border-[#353943] bg-[#20232B] p-5">
          <h2 className="font-semibold text-[#F1F3F8]">Existing plans</h2>
          {plansLoading ? <p role="status" className="py-5 text-sm text-[#A7ADBB]">Loading plans...</p> : plansError ? <div role="alert" className="py-4 text-sm text-rose-200"><p>{plansError}</p><button type="button" onClick={() => {
            setPlansLoading(true)
            setPlansError('')
            setPlanRetry((attempt) => attempt + 1)
          }} className="mt-2 underline">Retry</button></div> : plans.length === 0 ? <p className="py-5 text-sm text-[#A7ADBB]">No plans exist for this employee yet.</p> : (
            <ul className="mt-3 space-y-2">
              {plans.map((plan) => <li key={plan.id}>
                <button type="button" onClick={() => {
                  setDetailsError('')
                  setDetailsLoading(!detailsByPlanId[plan.id])
                  setSelectedPlanId(plan.id)
                }} aria-pressed={selectedPlanId === plan.id} className={`w-full rounded-lg border p-3 text-left transition ${selectedPlanId === plan.id ? 'border-indigo-400/50 bg-indigo-500/10' : 'border-[#353943] bg-[#17191F] hover:border-[#4A5060]'}`}>
                  <span className="block break-words text-sm font-medium text-[#F1F3F8]">{plan.title}</span>
                  <span className="mt-1 block text-xs text-[#858C9A]">Created {new Date(plan.created_at).toLocaleDateString()}</span>
                </button>
              </li>)}
            </ul>
          )}
        </div>

        <div className="min-w-0 rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-live="polite">
          <h2 className="font-semibold text-[#F1F3F8]">Plan details</h2>
          {detailsLoading ? <p role="status" className="py-5 text-sm text-[#A7ADBB]">Loading plan tasks...</p> : detailsError ? <div role="alert" className="py-4 text-sm text-rose-200"><p>{detailsError}</p><button type="button" onClick={() => {
            setDetailsLoading(true)
            setDetailsError('')
            setDetailRetry((attempt) => attempt + 1)
          }} className="mt-2 underline">Retry</button></div> : planDetails && selectedPlan ? (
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
