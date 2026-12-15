import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { createInvitation, getPendingInvitations, revokeInvitation } from '../../services/invitationApi'
import { getEmployees } from '../../services/employeeApi'
import type { Employee } from '../../types/employee'
import type { Invitation, InvitationCreateResponse, InvitationRole } from '../../types/invitation'

function getRequestError(error: unknown, fallback: string): string {
  if (axios.isAxiosError<{ detail?: string }>(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
  }
  return fallback
}

export default function Invitations() {
  const [searchParams] = useSearchParams()
  const requestedEmployeeId = searchParams.get('employee_id')
  const prefillHandled = useRef(false)
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [employees, setEmployees] = useState<Employee[]>([])
  const [recent, setRecent] = useState<Invitation[]>([])
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<InvitationRole>('employee')
  const [employeeId, setEmployeeId] = useState('')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [revokingId, setRevokingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [activationLink, setActivationLink] = useState<string | null>(null)
  const [copyMessage, setCopyMessage] = useState('')
  const [currentTime, setCurrentTime] = useState<number | null>(null)

  
  

  const prefillRequestedEmployee = useCallback((employeeList: Employee[]) => {
    if (prefillHandled.current || !requestedEmployeeId) return

    const requestedEmployee = employeeList.find(
      (employee) => employee.id === Number(requestedEmployeeId),
    )

    if (
      requestedEmployee
      && requestedEmployee.is_active
      && requestedEmployee.invitation_eligible === true
      && requestedEmployee.account_status === 'no_account'
    ) {
      setEmail(requestedEmployee.email)
      setEmployeeId(String(requestedEmployee.id))
      prefillHandled.current = true
    }
  }, [requestedEmployeeId])


  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [pending, employeeList] = await Promise.all([getPendingInvitations(), getEmployees()])
      setInvitations(pending)
      setEmployees(employeeList)
      prefillRequestedEmployee(employeeList)
    } catch (loadError) {
      setError(getRequestError(loadError, 'Invitations or employee records could not be loaded.'))
    } finally {
      setLoading(false)
    }
  }, [prefillRequestedEmployee])

  useEffect(() => {
    let active = true

    async function initializeData() {
      try {
        const [pending, employeeList] = await Promise.all([
          getPendingInvitations(),
          getEmployees(),
        ])

        if (!active) return

        setInvitations(pending)
        setEmployees(employeeList)
        prefillRequestedEmployee(employeeList)
      } catch (loadError) {
        if (active) {
          setError(
            getRequestError(
              loadError,
              'Invitations or employee records could not be loaded.',
            ),
          )
        }
      } finally {
        if (active) {
          setLoading(false)
        }
      }
    }

    void initializeData()

    return () => {
      active = false
    }
  }, [prefillRequestedEmployee])

  useEffect(() => {
    const updateTime = () => setCurrentTime(Date.now())

    const timeoutId = window.setTimeout(updateTime, 0)
    const intervalId = window.setInterval(updateTime, 60_000)

    return () => {
      window.clearTimeout(timeoutId)
      window.clearInterval(intervalId)
    }
  }, [])

  

  const matchingEmployees = useMemo(() => {
    const normalizedEmail = email.trim().toLowerCase()
    if (!normalizedEmail) return []
    return employees.filter((employee) => (
      employee.is_active
      && employee.invitation_eligible === true
      && employee.account_status === 'no_account'
      && employee.email.trim().toLowerCase() === normalizedEmail
      && !invitations.some((invitation) => invitation.email.trim().toLowerCase() === normalizedEmail)
    ))
  }, [email, employees, invitations])

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setActivationLink(null)
    setCopyMessage('')
    setSubmitting(true)
    try {
      const request = {
        email: email.trim(),
        role,
        ...(employeeId ? { employee_id: Number(employeeId) } : {}),
      }
      const created: InvitationCreateResponse = await createInvitation(request)
      const link = new URL('/activate', window.location.origin)
      link.searchParams.set('token', created.token)
      setActivationLink(link.toString())
      const recentInvitation: Invitation = {
        id: created.id,
        email: created.email,
        role: created.role,
        employee_id: created.employee_id,
        created_at: created.created_at,
        expires_at: created.expires_at,
        used_at: created.used_at,
        revoked_at: created.revoked_at,
      }
      setRecent((current) => [recentInvitation, ...current.filter((item) => item.id !== recentInvitation.id)])
      setEmail('')
      setEmployeeId('')
      await loadData()
    } catch (createError) {
      setError(getRequestError(createError, 'The invitation could not be created. Please try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleRevoke(invitation: Invitation) {
    setError(null)
    setRevokingId(invitation.id)
    try {
      const revoked = await revokeInvitation(invitation.id)
      setInvitations((current) => current.filter((item) => item.id !== invitation.id))
      setRecent((current) => [revoked, ...current.filter((item) => item.id !== revoked.id)])
    } catch (revokeError) {
      setError(getRequestError(revokeError, 'The invitation could not be revoked. Please try again.'))
    } finally {
      setRevokingId(null)
    }
  }

  async function copyLink() {
    if (!activationLink) return
    try {
      await navigator.clipboard.writeText(activationLink)
      setCopyMessage('Activation link copied.')
    } catch {
      setCopyMessage('Copy was unavailable. Select and copy the link above.')
    }
  }

  const displayedInvitations = [
    ...recent,
    ...invitations.filter((item) => !recent.some((recentItem) => recentItem.id === item.id)),
  ]

  return (
    <section className="mx-auto w-full max-w-4xl space-y-6 overflow-y-auto pb-8" aria-labelledby="invitations-title">
      <header>
        <h1 id="invitations-title" className="text-2xl font-semibold text-[#F1F3F8]">Invitations</h1>
        <p className="mt-1 text-sm text-[#A7ADBB]">Invite employees and managers to activate their OnboardIQ accounts.</p>
      </header>

      {error && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">{error}</p>}

      <form onSubmit={(event) => void handleCreate(event)} className="space-y-4 rounded-xl border border-[#353943] bg-[#20232B] p-5">
        <h2 className="text-base font-semibold text-[#F1F3F8]">Create invitation</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="invite-email" className="mb-1.5 block text-sm text-[#A7ADBB]">Email address</label>
            <input id="invite-email" type="email" required maxLength={320} value={email} onChange={(event) => { setEmail(event.target.value); setEmployeeId('') }} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400" placeholder="person@example.com" />
          </div>
          <div>
            <label htmlFor="invite-role" className="mb-1.5 block text-sm text-[#A7ADBB]">Account role</label>
            <select id="invite-role" value={role} onChange={(event) => setRole(event.target.value as InvitationRole)} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400">
              <option value="employee">Employee</option>
              <option value="manager">Manager</option>
            </select>
          </div>
        </div>
        <div>
          <label htmlFor="invite-employee" className="mb-1.5 block text-sm text-[#A7ADBB]">Link to an existing employee (optional)</label>
          <select id="invite-employee" value={employeeId} onChange={(event) => setEmployeeId(event.target.value)} className="w-full rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400">
            <option value="">Do not link an employee</option>
            {matchingEmployees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name} · {employee.email} · {employee.department}</option>)}
          </select>
          <p className="mt-1.5 text-xs leading-5 text-[#858C9A]">Only active records with an exact email match are shown. Linking is always explicit; the server checks that the employee is not already linked.</p>
          {email.trim() && matchingEmployees.length === 0 && <p className="mt-1 text-xs text-[#858C9A]">No eligible active employee record is available for this email.</p>}
        </div>
        <button type="submit" disabled={submitting} className="rounded-lg bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-400 disabled:cursor-wait disabled:opacity-60">{submitting ? 'Creating…' : 'Create invitation'}</button>
      </form>

      {activationLink && (
        <section className="rounded-xl border border-indigo-400/30 bg-indigo-950/20 p-5" aria-labelledby="activation-link-title">
          <h2 id="activation-link-title" className="font-semibold text-[#F1F3F8]">Activation link</h2>
          <p className="mt-1 text-sm text-[#A7ADBB]">Share this link securely with the invitee. It is held only in this page's memory and will not be available after leaving or refreshing.</p>
          <div className="mt-3 flex flex-col gap-2 sm:flex-row">
            <input aria-label="Activation link" readOnly value={activationLink} onFocus={(event) => event.currentTarget.select()} className="min-w-0 flex-1 rounded-lg border border-[#353943] bg-[#17191F] px-3 py-2 text-sm text-[#D4D8E1]" />
            <button type="button" onClick={() => void copyLink()} className="rounded-lg bg-[#353943] px-4 py-2 text-sm font-medium text-white hover:bg-[#414754]">Copy link</button>
          </div>
          {copyMessage && <p role="status" className="mt-2 text-sm text-indigo-200">{copyMessage}</p>}
        </section>
      )}

      <section className="rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-labelledby="invitation-list-title">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="invitation-list-title" className="font-semibold text-[#F1F3F8]">Invitations</h2>
            <p className="mt-1 text-xs text-[#858C9A]">The server lists currently pending invitations. Recent actions below are visible for this page session.</p>
          </div>
          <button type="button" onClick={() => void loadData()} disabled={loading} className="rounded-lg bg-[#353943] px-3 py-2 text-sm text-white hover:bg-[#414754] disabled:opacity-60">Refresh</button>
        </div>
        {loading ? <p role="status" className="py-6 text-sm text-[#A7ADBB]">Loading invitations…</p> : displayedInvitations.length === 0 ? <p className="py-6 text-sm text-[#A7ADBB]">There are no pending invitations.</p> : (
          <ul className="mt-4 divide-y divide-[#353943]">
            {displayedInvitations.map((invitation) => {
              const isRevoked = invitation.revoked_at !== null
              const isExpired = currentTime !== null
                && new Date(invitation.expires_at).getTime() <= currentTime
              const canRevoke = !isRevoked && invitation.used_at === null && invitations.some((item) => item.id === invitation.id)
              const invitationStatus = isRevoked ? 'Revoked' : invitation.used_at ? 'Used' : isExpired ? 'Expired' : 'Pending'
              return (
                <li key={invitation.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="break-all text-sm font-medium text-[#F1F3F8]">{invitation.email}</p>
                    <p className="mt-1 text-xs text-[#A7ADBB]">{invitation.role} · {invitationStatus} · Expires {new Date(invitation.expires_at).toLocaleString()}</p>
                    {invitation.employee_id !== null && <p className="mt-1 text-xs text-[#858C9A]">Linked employee ID: {invitation.employee_id}</p>}
                  </div>
                  {canRevoke && <button type="button" onClick={() => void handleRevoke(invitation)} disabled={revokingId === invitation.id} className="self-start rounded-lg border border-rose-400/30 px-3 py-2 text-sm text-rose-200 hover:bg-rose-950/30 disabled:opacity-60 sm:self-auto">{revokingId === invitation.id ? 'Revoking…' : 'Revoke'}</button>}
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </section>
  )
}
