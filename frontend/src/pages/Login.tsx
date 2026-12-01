
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'

import { useAuth } from '../components/auth/AuthContext'
import type { UserRole } from '../services/authApi'

const roleHome: Record<UserRole, string> = {
    employee: '/employee',
    manager: '/manager',
    admin: '/admin',
}

export default function Login() {
    const { user, loading, login } = useAuth()
    const navigate = useNavigate()

    const [email, setEmail] = useState('')
    const [password, setPassword] = useState('')
    const [error, setError] = useState('')
    const [submitting, setSubmitting] = useState(false)

    if (loading) {
        return <div className="p-8 text-center text-gray-400">Checking session...</div>
    }

    if (user) {
        return <Navigate to={roleHome[user.role]} replace />
    }

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        setError('')
        setSubmitting(true)

        try {
            const authenticatedUser = await login({ email, password })
            navigate(roleHome[authenticatedUser.role], { replace: true })
        } catch {
            setError('Invalid email or password. Please try again.')
        } finally {
            setSubmitting(false)
        }
    }

    return (
        <main className="flex min-h-screen items-center justify-center bg-[#111318] px-4">
            <form
                onSubmit={handleSubmit}
                className="w-full max-w-md space-y-6 rounded-2xl border border-white/10 bg-[#1b1e26] p-8 shadow-xl"
            >
                <div className="space-y-2 text-center">
                    <h1 className="text-2xl font-semibold text-white">OnboardIQ</h1>
                    <p className="text-sm text-gray-400">
                        Sign in to your workspace
                    </p>
                </div>

                <div className="space-y-2">
                    <label htmlFor="email" className="block text-sm text-gray-300">
                        Email
                    </label>
                    <input
                        id="email"
                        type="email"
                        autoComplete="username"
                        required
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        className="w-full rounded-lg border border-white/10 bg-[#111318] px-4 py-3 text-white outline-none focus:border-indigo-500"
                        placeholder="you@company.com"
                    />
                </div>

                <div className="space-y-2">
                    <label htmlFor="password" className="block text-sm text-gray-300">
                        Password
                    </label>
                    <input
                        id="password"
                        type="password"
                        autoComplete="current-password"
                        required
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        className="w-full rounded-lg border border-white/10 bg-[#111318] px-4 py-3 text-white outline-none focus:border-indigo-500"
                        placeholder="Enter your password"
                    />
                </div>

                {error && (
                    <p role="alert" className="text-sm text-red-400">
                        {error}
                    </p>
                )}

                <button
                    type="submit"
                    disabled={submitting}
                    className="w-full rounded-lg bg-indigo-600 px-4 py-3 font-medium text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                    {submitting ? 'Signing in...' : 'Sign in'}
                </button>
            </form>
        </main>
    )
}
