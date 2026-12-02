import axios from 'axios'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { createEmployee, getEmployees, updateEmployee } from '../../services/employeeApi'
import { getPendingInvitations } from '../../services/invitationApi'
import type {
  Employee,
  EmployeeAccountStatus,
  EmployeeCreateRequest,
} from '../../types/employee'
import type { Invitation } from '../../types/invitation'

const emptyForm: EmployeeCreateRequest = {
  name: '',
  email: '',
  department: '',
  role: '',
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

export default function EmployeeManagement() {
  const navigate = useNavigate()
  const [employees, setEmployees] = useState<Employee[]>([])
  const [pendingInvitations, setPendingInvitations] = useState<Invitation[]>([])
  const [form, setForm] = useState<EmployeeCreateRequest>(emptyForm)
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null)
  const [editForm, setEditForm] = useState<EmployeeCreateRequest>(emptyForm)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadEmployees = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [employeeList, invitations] = await Promise.all([
        getEmployees(),
        getPendingInvitations(),
      ])
      setEmployees(employeeList)
      setPendingInvitations(invitations)
    } catch (loadError) {
      setError(getErrorMessage(loadError, 'Could not load employees. Please try again.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadEmployees()
  }, [loadEmployees])

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setSuccess('')
    try {
      await createEmployee({
        name: form.name.trim(),
        email: form.email.trim(),
        department: form.department.trim(),
        role: form.role.trim(),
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

  function hasPendingInviteForEmail(employee: Employee): boolean {
    return pendingInvitations.some(
      (invitation) => normalizeEmail(invitation.email) === normalizeEmail(employee.email),
    )
  }

  function inviteEmployee(employee: Employee) {
    navigate(`/admin/invitations?employee_id=${employee.id}`)
  }

  function renderEmployeeForm(
    values: EmployeeCreateRequest,
    setValues: (value: EmployeeCreateRequest) => void,
    formId: string,
  ) {
    const fields: Array<{ key: keyof EmployeeCreateRequest; label: string; type?: string }> = [
      { key: 'name', label: 'Full name' },
      { key: 'email', label: 'Email', type: 'email' },
      { key: 'department', label: 'Department' },
      { key: 'role', label: 'Job role' },
    ]

    return (
      <div className="grid gap-3 sm:grid-cols-2">
        {fields.map((field) => (
          <div key={`${formId}-${field.key}`}>
            <label htmlFor={`${formId}-${field.key}`} className="mb-1.5 block text-sm text-[#A7ADBB]">{field.label}</label>
            <input
              id={`${formId}-${field.key}`}
              type={field.type ?? 'text'}
              required
              maxLength={field.key === 'email' ? 320 : undefined}
              value={values[field.key]}
              onChange={(event) => setValues({ ...values, [field.key]: event.target.value })}
              className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400"
            />
          </div>
        ))}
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
                      <div><p className="text-[11px] uppercase tracking-wide text-[#858C9A]">Account</p><span className={`mt-1 inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${accountStatus.classes}`}>{accountStatus.label}</span></div>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-2">
                      <span className={`self-center rounded-full px-2.5 py-1 text-xs ${employee.is_active ? 'bg-emerald-400/10 text-emerald-300' : 'bg-[#353943] text-[#A7ADBB]'}`}>{employee.is_active ? 'Active' : 'Inactive'}</span>
                      <button type="button" onClick={() => startEditing(employee)} className="rounded-lg bg-[#353943] px-3 py-2 text-sm text-white hover:bg-[#414754]">Edit</button>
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
            {renderEmployeeForm(editForm, setEditForm, 'edit-employee')}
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
