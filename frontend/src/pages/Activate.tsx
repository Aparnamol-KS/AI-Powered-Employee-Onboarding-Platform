import { useEffect, useRef, useState, type FormEvent } from 'react'
import axios from 'axios'
import { useLocation, useNavigate } from 'react-router-dom'
import { activateInvitation, inspectInvitation } from '../services/invitationApi'

type InspectionState = 'checking' | 'valid' | 'invalid' | 'error'

function getActivationError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 400) return 'This invitation is invalid, expired, revoked, or has already been used.'
    if (error.response?.status === 422) return 'Choose a password that meets the requirements and try again.'
  }
  return 'We could not activate this account right now. Please try again.'
}

export default function Activate() {
  const location = useLocation()
  const navigate = useNavigate()
  const [token] = useState(() => new URLSearchParams(location.search).get('token') ?? '')
  const inspectionStarted = useRef(false)
  const [inspection, setInspection] = useState<InspectionState>(token ? 'checking' : 'invalid')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [activated, setActivated] = useState(false)

  useEffect(() => {
    const params = new URLSearchParams(location.search)
    if (params.has('token')) {
      params.delete('token')
      const search = params.toString()
      navigate({ pathname: location.pathname, search: search ? `?${search}` : '', hash: location.hash }, { replace: true })
    }

    if (!token || inspectionStarted.current) return
    inspectionStarted.current = true
    void inspectInvitation(token)
      .then(({ valid }) => setInspection(valid ? 'valid' : 'invalid'))
      .catch(() => setInspection('error'))
  }, [location.hash, location.pathname, location.search, navigate, token])

  useEffect(() => {
    if (!activated) return
    const timer = window.setTimeout(() => navigate('/login', { replace: true }), 1800)
    return () => window.clearTimeout(timer)
  }, [activated, navigate])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (password !== confirmation) {
      setError('The passwords do not match.')
      return
    }
    setSubmitting(true)
    try {
      await activateInvitation({ token, password })
      setPassword('')
      setConfirmation('')
      setActivated(true)
    } catch (activationError) {
      setError(getActivationError(activationError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#111318] px-4 py-8 text-[#F1F3F8]">
      <section className="w-full max-w-md space-y-5 rounded-2xl border border-white/10 bg-[#1b1e26] p-6 shadow-xl sm:p-8">
        <header className="space-y-2 text-center">
          <h1 className="text-2xl font-semibold">Activate your account</h1>
          <p className="text-sm text-[#A7ADBB]">OnboardIQ invitations expire 48 hours after they are created.</p>
        </header>

        {inspection === 'checking' && <p role="status" className="text-center text-sm text-[#A7ADBB]">Checking invitation…</p>}
        {inspection === 'invalid' && <p role="alert" className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200">This invitation is invalid, expired, revoked, or has already been used. Ask your administrator for a new invitation.</p>}
        {inspection === 'error' && <div role="alert" className="space-y-3 rounded-lg border border-rose-400/30 bg-rose-950/30 p-3 text-sm text-rose-200"><p>We could not verify this invitation. Check your connection and retry.</p><button type="button" onClick={() => { inspectionStarted.current = false; setInspection('checking'); void inspectInvitation(token).then(({ valid }) => setInspection(valid ? 'valid' : 'invalid')).catch(() => setInspection('error')) }} className="font-medium underline">Try again</button></div>}

        {inspection === 'valid' && !activated && (
          <>
            <p className="rounded-lg border border-emerald-400/20 bg-emerald-950/20 p-3 text-sm text-emerald-200">Invitation verified. The current API confirms validity but does not provide the invited email or role.</p>
            <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4">
              <div>
                <label htmlFor="new-password" className="mb-1.5 block text-sm text-[#D4D8E1]">Create password</label>
                <input id="new-password" type="password" autoComplete="new-password" minLength={12} maxLength={1024} required value={password} onChange={(event) => setPassword(event.target.value)} className="w-full rounded-lg border border-white/10 bg-[#111318] px-4 py-3 text-white outline-none focus:border-indigo-500" />
                <p className="mt-1 text-xs text-[#858C9A]">Use at least 12 characters.</p>
              </div>
              <div>
                <label htmlFor="confirm-password" className="mb-1.5 block text-sm text-[#D4D8E1]">Confirm password</label>
                <input id="confirm-password" type="password" autoComplete="new-password" minLength={12} maxLength={1024} required value={confirmation} onChange={(event) => setConfirmation(event.target.value)} className="w-full rounded-lg border border-white/10 bg-[#111318] px-4 py-3 text-white outline-none focus:border-indigo-500" />
              </div>
              {error && <p role="alert" className="text-sm text-rose-300">{error}</p>}
              <button type="submit" disabled={submitting} className="w-full rounded-lg bg-indigo-600 px-4 py-3 font-medium text-white hover:bg-indigo-500 disabled:opacity-60">{submitting ? 'Activating…' : 'Activate account'}</button>
            </form>
          </>
        )}

        {activated && <p role="status" className="rounded-lg border border-emerald-400/20 bg-emerald-950/20 p-4 text-center text-sm text-emerald-200">Your account is active. Redirecting you to sign in…</p>}
      </section>
    </main>
  )
}
