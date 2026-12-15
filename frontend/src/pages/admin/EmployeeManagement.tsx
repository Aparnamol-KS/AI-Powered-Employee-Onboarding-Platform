import axios from 'axios'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { createEmployee, deleteEmployee, getEmployees, updateEmployee } from '../../services/employeeApi'
import { getPendingInvitations } from '../../services/invitationApi'
import { getOnboardingTemplates } from '../../services/onboardingTemplateApi'
import type {
  Employee,
  EmployeeAccountStatus,
  EmployeeCreateRequest,
  ExperienceLevel,
} from '../../types/employee'
import { EXPERIENCE_LEVELS } from '../../types/employee'
import type { Invitation } from '../../types/invitation'
import type { OnboardingTemplate } from '../../types/onboardingTemplate'

type EmployeeFormValues = Omit<EmployeeCreateRequest, 'experience_level'> & {
  experience_level: ExperienceLevel | ''
}

type EmployeeListField = 'technical_skills' | 'technology_stack'

const emptyForm: EmployeeFormValues = {
  name: '',
  email: '',
  department: '',
  role: '',
  experience_level: '',
  previous_experience: '',
  technical_skills: [],
  technology_stack: [],
  joining_date: '',
  template_id: null,
}

function getErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError<{ detail?: string }>(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
  }
  return fallback
}

function getAccountStatus(status: EmployeeAccountStatus | undefined): { label: string; classes: string } {
  switch (status) {
    case 'activated':
      return { label: 'Account activated', classes: 'bg-emerald-400/10 text-emerald-300' }
    case 'invitation_pending':
      return { label: 'Invitation pending', classes: 'bg-amber-400/10 text-amber-200' }
    case 'no_account':
      return { label: 'No linked account', classes: 'bg-[#353943] text-[#C3C8D3]' }
    default:
      return { label: 'Status unavailable', classes: 'bg-[#353943] text-[#A7ADBB]' }
  }
}

function normalizeEmail(email: string): string {
  return email.trim().toLowerCase()
}

function normalizeTemplateField(value: string): string {
  return value.trim().toLowerCase()
}

function normalizeEntries(entries: string[] | null | undefined): string[] | null {
  const normalized = (entries ?? [])
    .map((entry) => entry.trim())
    .filter(Boolean)
  return normalized.length > 0 ? normalized : null
}

export default function EmployeeManagement() {
  const navigate = useNavigate()
  const [employees, setEmployees] = useState<Employee[]>([])
  const [pendingInvitations, setPendingInvitations] = useState<Invitation[]>([])
  const [templates, setTemplates] = useState<OnboardingTemplate[]>([])
  const [form, setForm] = useState<EmployeeFormValues>(emptyForm)
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null)
  const [editForm, setEditForm] = useState<EmployeeFormValues>(emptyForm)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [deletingEmployeeId, setDeletingEmployeeId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadEmployees = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [employeeList, invitations, activeTemplates] = await Promise.all([
        getEmployees(),
        getPendingInvitations(),
        getOnboardingTemplates(),
      ])
      setEmployees(employeeList)
      setPendingInvitations(invitations)
      setTemplates(activeTemplates)
    } catch (loadError) {
      setError(getErrorMessage(loadError, 'Could not load employees. Please try again.'))
    } finally {
      setLoading(false)
    }
  }, [])


  useEffect(() => {
    let active = true

    async function initializeEmployees() {
      try {
        const [employeeList, invitations, activeTemplates] = await Promise.all([
          getEmployees(),
          getPendingInvitations(),
          getOnboardingTemplates(),
        ])

        if (!active) return

        setEmployees(employeeList)
        setPendingInvitations(invitations)
        setTemplates(activeTemplates)
      } catch (loadError) {
        if (active) {
          setError(getErrorMessage(loadError, 'Could not load employees. Please try again.'))
        }
      } finally {
        if (active) {
          setLoading(false)
        }
      }
    }

    void initializeEmployees()

    return () => {
      active = false
    }
  }, [])

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setSuccess('')
    try {
      if (!form.experience_level) return
      await createEmployee({
        name: form.name.trim(),
        email: form.email.trim(),
        department: form.department.trim(),
        role: form.role.trim(),
        experience_level: form.experience_level,
        previous_experience: form.previous_experience?.trim() || null,
        technical_skills: normalizeEntries(form.technical_skills),
        technology_stack: normalizeEntries(form.technology_stack),
        joining_date: form.joining_date || null,
        template_id: form.template_id ?? null,
      })
      setForm(emptyForm)
      setSuccess('Employee record created. No user account or invitation was created.')
      await loadEmployees()
    } catch (createError) {
      setError(getErrorMessage(createError, 'Could not create the employee record.'))
    } finally {
      setSaving(false)
    }
  }

  function startEditing(employee: Employee) {
    setEditingEmployee(employee)
    setEditForm({
      name: employee.name,
      email: employee.email,
      department: employee.department,
      role: employee.role,
      experience_level: employee.experience_level ?? '',
      previous_experience: employee.previous_experience ?? '',
      technical_skills: employee.technical_skills ?? [],
      technology_stack: employee.technology_stack ?? [],
      joining_date: employee.joining_date ?? '',
      template_id: templates.some((template) => (
        template.id === employee.template_id
        && normalizeTemplateField(template.department) === normalizeTemplateField(employee.department)
        && normalizeTemplateField(template.role) === normalizeTemplateField(employee.role)
      )) ? employee.template_id : null,
    })
    setError('')
    setSuccess('')
  }

  async function handleUpdate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editingEmployee) return
    setSaving(true)
    setError('')
    setSuccess('')
    try {
      await updateEmployee(editingEmployee.id, {
        name: editForm.name.trim(),
        email: editForm.email.trim(),
        department: editForm.department.trim(),
        role: editForm.role.trim(),
        experience_level: editForm.experience_level || null,
        previous_experience: editForm.previous_experience?.trim() || null,
        technical_skills: normalizeEntries(editForm.technical_skills),
        technology_stack: normalizeEntries(editForm.technology_stack),
        joining_date: editForm.joining_date || null,
        template_id: editForm.template_id ?? null,
      })
      setEditingEmployee(null)
      setSuccess('Employee details updated.')
      await loadEmployees()
    } catch (updateError) {
      setError(getErrorMessage(updateError, 'Could not update the employee record.'))
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(employee: Employee) {
    if (deletingEmployeeId !== null) return
    const confirmed = window.confirm(
      `Permanently delete ${employee.name} (${employee.email})? This cannot be undone. `
      + 'The employee account, invitations linked to this employee, onboarding plans, '
      + 'tasks, and related manager assignments will also be deleted. Shared templates '
      + 'and company documents will remain.',
    )
    if (!confirmed) return

    setDeletingEmployeeId(employee.id)
    setError('')
    setSuccess('')
    try {
      await deleteEmployee(employee.id)
      setEmployees((current) => current.filter((item) => item.id !== employee.id))
      if (editingEmployee?.id === employee.id) {
        setEditingEmployee(null)
        setEditForm(emptyForm)
      }
      await loadEmployees()
      setSuccess(`${employee.name} and associated employee-owned data were deleted.`)
    } catch (deleteError) {
      setError(getErrorMessage(deleteError, `Could not delete ${employee.name}. Please try again.`))
    } finally {
      setDeletingEmployeeId(null)
    }
  }

  function hasPendingInviteForEmail(employee: Employee): boolean {
    return pendingInvitations.some(
      (invitation) => normalizeEmail(invitation.email) === normalizeEmail(employee.email),
    )
  }

  function inviteEmployee(employee: Employee) {
    navigate(`/admin/invitations?employee_id=${employee.id}`)
  }

  function templatesFor(department: string, role: string): OnboardingTemplate[] {
    return templates.filter((template) => (
      normalizeTemplateField(template.department) === normalizeTemplateField(department)
      && normalizeTemplateField(template.role) === normalizeTemplateField(role)
    ))
  }

  function updateEmployeeForm(
    values: EmployeeFormValues,
    setValues: (value: EmployeeFormValues) => void,
    field: 'department' | 'role',
    value: string,
  ) {
    const nextValues = { ...values, [field]: value }
    const matchingTemplates = templatesFor(nextValues.department, nextValues.role)
    const selectedTemplateIsValid = matchingTemplates.some(
      (template) => template.id === values.template_id,
    )
    setValues({
      ...nextValues,
      template_id: selectedTemplateIsValid
        ? values.template_id
        : matchingTemplates[0]?.id ?? null,
    })
  }

  function updateListEntry(
    values: EmployeeFormValues,
    setValues: (value: EmployeeFormValues) => void,
    field: EmployeeListField,
    index: number,
    value: string,
  ) {
    const entries = [...(values[field] ?? [])]
    entries[index] = value
    setValues({ ...values, [field]: entries })
  }

  function addListEntry(
    values: EmployeeFormValues,
    setValues: (value: EmployeeFormValues) => void,
    field: EmployeeListField,
  ) {
    setValues({ ...values, [field]: [...(values[field] ?? []), ''] })
  }

  function removeListEntry(
    values: EmployeeFormValues,
    setValues: (value: EmployeeFormValues) => void,
    field: EmployeeListField,
    index: number,
  ) {
    setValues({
      ...values,
      [field]: (values[field] ?? []).filter((_, entryIndex) => entryIndex !== index),
    })
  }

  function renderEmployeeForm(
    values: EmployeeFormValues,
    setValues: (value: EmployeeFormValues) => void,
    formId: string,
    existingEmployee?: Employee,
  ) {
    const departments = Array.from(new Set([
      ...templates.map((template) => template.department),
      ...(existingEmployee ? [existingEmployee.department] : []),
    ])).sort()
    const roles = Array.from(new Set([
      ...templates
        .filter((template) => (
          normalizeTemplateField(template.department)
          === normalizeTemplateField(values.department)
        ))
        .map((template) => template.role),
      ...(existingEmployee && existingEmployee.department === values.department
        ? [existingEmployee.role]
        : []),
    ])).sort()
    const matchingTemplates = templatesFor(values.department, values.role)
    const selectedTemplate = matchingTemplates.find(
      (template) => template.id === values.template_id,
    )

    return (
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor={`${formId}-name`} className="mb-1.5 block text-sm text-[#A7ADBB]">Full name</label>
          <input id={`${formId}-name`} required value={values.name} onChange={(event) => setValues({ ...values, name: event.target.value })} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400" />
        </div>
        <div>
          <label htmlFor={`${formId}-email`} className="mb-1.5 block text-sm text-[#A7ADBB]">Email</label>
          <input id={`${formId}-email`} type="email" required maxLength={320} value={values.email} onChange={(event) => setValues({ ...values, email: event.target.value })} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400" />
        </div>
        <div>
          <label htmlFor={`${formId}-department`} className="mb-1.5 block text-sm text-[#A7ADBB]">Department</label>
          <select id={`${formId}-department`} required value={values.department} onChange={(event) => updateEmployeeForm(values, setValues, 'department', event.target.value)} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400">
            <option value="">Select a department</option>
            {departments.map((department) => <option key={department} value={department}>{department}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${formId}-role`} className="mb-1.5 block text-sm text-[#A7ADBB]">Job role</label>
          <select id={`${formId}-role`} required disabled={!values.department} value={values.role} onChange={(event) => updateEmployeeForm(values, setValues, 'role', event.target.value)} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400 disabled:opacity-50">
            <option value="">Select a role</option>
            {roles.map((role) => <option key={role} value={role}>{role}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${formId}-experience-level`} className="mb-1.5 block text-sm text-[#A7ADBB]">
            Experience level{existingEmployee?.experience_level == null && existingEmployee ? ' (Optional for existing profile)' : ''}
          </label>
          <select
            id={`${formId}-experience-level`}
            required={!existingEmployee || existingEmployee.experience_level != null}
            value={values.experience_level}
            onChange={(event) => setValues({ ...values, experience_level: event.target.value as ExperienceLevel | '' })}
            className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400"
          >
            <option value="">Select experience level</option>
            {EXPERIENCE_LEVELS.map((level) => <option key={level} value={level}>{level}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${formId}-joining-date`} className="mb-1.5 block text-sm text-[#A7ADBB]">Joining date (Optional)</label>
          <input
            id={`${formId}-joining-date`}
            type="date"
            value={values.joining_date ?? ''}
            onChange={(event) => setValues({ ...values, joining_date: event.target.value })}
            className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400"
          />
        </div>
        <div className="sm:col-span-2">
          <label htmlFor={`${formId}-previous-experience`} className="mb-1.5 block text-sm text-[#A7ADBB]">Previous experience (Optional)</label>
          <textarea
            id={`${formId}-previous-experience`}
            maxLength={4000}
            rows={3}
            value={values.previous_experience ?? ''}
            onChange={(event) => setValues({ ...values, previous_experience: event.target.value })}
            className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400"
          />
        </div>
        <div>
          <label className="mb-1.5 block text-sm text-[#A7ADBB]">Technical skills (Optional)</label>
          <div className="space-y-2">
            {(values.technical_skills ?? []).map((entry, index) => (
              <div key={`skill-${index}`} className="flex gap-2">
                <input
                  aria-label={`Technical skill ${index + 1}`}
                  maxLength={100}
                  value={entry}
                  onChange={(event) => updateListEntry(values, setValues, 'technical_skills', index, event.target.value)}
                  className="min-w-0 flex-1 rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2 text-sm text-white outline-none focus:border-indigo-400"
                />
                <button type="button" onClick={() => removeListEntry(values, setValues, 'technical_skills', index)} className="rounded-lg px-2 text-sm text-[#A7ADBB] hover:bg-[#353943]">Remove</button>
              </div>
            ))}
            <button type="button" onClick={() => addListEntry(values, setValues, 'technical_skills')} className="rounded-lg border border-[#454B58] px-3 py-2 text-xs text-[#D4D8E1] hover:border-indigo-400/50">Add skill</button>
          </div>
        </div>
        <div>
          <label className="mb-1.5 block text-sm text-[#A7ADBB]">Technology stack (Optional)</label>
          <div className="space-y-2">
            {(values.technology_stack ?? []).map((entry, index) => (
              <div key={`technology-${index}`} className="flex gap-2">
                <input
                  aria-label={`Technology stack item ${index + 1}`}
                  maxLength={100}
                  value={entry}
                  onChange={(event) => updateListEntry(values, setValues, 'technology_stack', index, event.target.value)}
                  className="min-w-0 flex-1 rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2 text-sm text-white outline-none focus:border-indigo-400"
                />
                <button type="button" onClick={() => removeListEntry(values, setValues, 'technology_stack', index)} className="rounded-lg px-2 text-sm text-[#A7ADBB] hover:bg-[#353943]">Remove</button>
              </div>
            ))}
            <button type="button" onClick={() => addListEntry(values, setValues, 'technology_stack')} className="rounded-lg border border-[#454B58] px-3 py-2 text-xs text-[#D4D8E1] hover:border-indigo-400/50">Add technology</button>
          </div>
        </div>
        <div className="sm:col-span-2">
          <label htmlFor={`${formId}-template`} className="mb-1.5 block text-sm text-[#A7ADBB]">Onboarding template</label>
          <select id={`${formId}-template`} value={values.template_id ?? ''} onChange={(event) => setValues({ ...values, template_id: event.target.value ? Number(event.target.value) : null })} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400">
            <option value="">No template selected</option>
            {matchingTemplates.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
          </select>
          <p className="mt-1.5 text-xs text-[#858C9A]">
            {selectedTemplate?.description ?? (matchingTemplates.length === 0
              ? 'No active template matches this department and role. You can save the employee without a template.'
              : 'A matching template is suggested. You can change it or select no template.')}
          </p>
        </div>
      </div>
    )
  }

  return (
    <section className="mx-auto w-full max-w-5xl space-y-6 overflow-y-auto pb-8" aria-labelledby="employee-management-title">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 id="employee-management-title" className="text-2xl font-semibold text-[#F1F3F8]">Employee Management</h1>
          <p className="mt-1 text-sm text-[#A7ADBB]">Manage employee records and explicitly invite eligible employees.</p>
        </div>
        <button type="button" onClick={() => void loadEmployees()} disabled={loading} className="rounded-lg bg-[#353943] px-3 py-2 text-sm text-white hover:bg-[#414754] disabled:opacity-60">Refresh</button>
      </header>

      {error && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">{error}</p>}
      {success && <p role="status" className="rounded-lg border border-emerald-400/20 bg-emerald-950/20 p-3 text-sm text-emerald-200">{success}</p>}

      <form onSubmit={(event) => void handleCreate(event)} className="space-y-4 rounded-xl border border-[#353943] bg-[#20232B] p-5">
        <div>
          <h2 className="font-semibold text-[#F1F3F8]">Create employee record</h2>
          <p className="mt-1 text-xs text-[#858C9A]">This creates an employee profile only. It does not create an account or send an invitation.</p>
        </div>
        {renderEmployeeForm(form, setForm, 'create-employee')}
        <button type="submit" disabled={saving} className="rounded-lg bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 disabled:opacity-60">{saving ? 'Saving...' : 'Create employee'}</button>
      </form>

      <section className="rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-labelledby="employee-list-title">
        <h2 id="employee-list-title" className="font-semibold text-[#F1F3F8]">Employees</h2>
        {loading ? <p role="status" className="py-8 text-sm text-[#A7ADBB]">Loading employees...</p> : error && employees.length === 0 ? null : employees.length === 0 ? <p className="py-8 text-sm text-[#A7ADBB]">No employee records yet. Create one above to get started.</p> : (
          <ul className="mt-3 divide-y divide-[#353943]">
            {employees.map((employee) => {
              const accountStatus = getAccountStatus(employee.account_status)
              const duplicatePendingInvite = hasPendingInviteForEmail(employee)
              const canInvite = employee.is_active
                && employee.invitation_eligible === true
                && employee.account_status === 'no_account'
                && !duplicatePendingInvite
              return (
                <li key={employee.id} className="py-4">
                  <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                    <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-2 xl:grid-cols-[1.1fr_1.2fr_1fr_1fr_1fr]">
                      <div className="min-w-0"><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Name</p><p className="mt-1 break-words text-sm font-medium text-[#F1F3F8]">{employee.name}</p></div>
                      <div className="min-w-0"><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Email</p><p className="mt-1 break-all text-sm text-[#D4D8E1]">{employee.email}</p></div>
                      <div><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Department</p><p className="mt-1 text-sm text-[#D4D8E1]">{employee.department}</p></div>
                      <div><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Job role</p><p className="mt-1 text-sm text-[#D4D8E1]">{employee.role}</p></div>
                      <div><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Template</p><p className="mt-1 text-sm text-[#D4D8E1]">{employee.onboarding_template?.name ?? 'None selected'}</p></div>
                      <div><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Account</p><span className={`mt-1 inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${accountStatus.classes}`}>{accountStatus.label}</span></div>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-2">
                      <span className={`self-center rounded-full px-2.5 py-1 text-xs ${employee.is_active ? 'bg-emerald-400/10 text-emerald-300' : 'bg-[#353943] text-[#A7ADBB]'}`}>{employee.is_active ? 'Active' : 'Inactive'}</span>
                      <button type="button" onClick={() => startEditing(employee)} disabled={deletingEmployeeId !== null} className="rounded-lg bg-[#353943] px-3 py-2 text-sm text-white hover:bg-[#414754] disabled:cursor-not-allowed disabled:opacity-50">Edit</button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(employee)}
                        disabled={deletingEmployeeId !== null || saving}
                        className="rounded-lg border border-rose-400/30 px-3 py-2 text-sm text-rose-200 hover:bg-rose-950/30 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {deletingEmployeeId === employee.id ? 'Deleting...' : 'Delete'}
                      </button>
                      {canInvite ? (
                        <button type="button" onClick={() => inviteEmployee(employee)} className="rounded-lg border border-indigo-400/40 px-3 py-2 text-sm text-indigo-200 hover:bg-indigo-400/10">Invite</button>
                      ) : duplicatePendingInvite ? (
                        <span className="self-center text-xs text-amber-200">Invitation already pending</span>
                      ) : null}
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </section>

      {editingEmployee && (
        <div className="fixed inset-0 z-40 flex items-center justify-center overflow-y-auto bg-black/70 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !saving) setEditingEmployee(null) }}>
          <form onSubmit={(event) => void handleUpdate(event)} className="w-full max-w-2xl space-y-4 rounded-2xl border border-[#353943] bg-[#20232B] p-5 shadow-2xl" role="dialog" aria-modal="true" aria-labelledby="edit-employee-title">
            <div className="flex items-start justify-between gap-3">
              <div><h2 id="edit-employee-title" className="font-semibold text-[#F1F3F8]">Edit employee</h2><p className="mt-1 text-xs text-[#A7ADBB]">Update this employee record. A linked account or pending invitation prevents changing its email.</p></div>
              <button type="button" onClick={() => setEditingEmployee(null)} disabled={saving} aria-label="Close edit form" className="rounded-lg px-2 py-1 text-[#A7ADBB] hover:bg-[#353943]">Close</button>
            </div>
            {error && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">{error}</p>}
            {renderEmployeeForm(editForm, setEditForm, 'edit-employee', editingEmployee)}
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setEditingEmployee(null)} disabled={saving} className="rounded-lg px-4 py-2 text-sm text-[#A7ADBB] hover:bg-[#353943]">Cancel</button>
              <button type="submit" disabled={saving} className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-400 disabled:opacity-60">{saving ? 'Saving...' : 'Save changes'}</button>
            </div>
          </form>
        </div>
      )}
    </section>
  )
}
