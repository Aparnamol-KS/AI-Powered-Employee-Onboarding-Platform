import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../../components/auth/useAuth'

const destinations = [
    { to: '/employee', label: 'Dashboard' },
    { to: '/employee/tasks', label: 'My Tasks' },
    { to: '/employee/coworker', label: 'AI Coworker' },
    { to: '/employee/profile', label: 'My Profile' },
]

function EmployeeNavigation() {
    return (
        <nav aria-label="Employee navigation" className="flex gap-1 overflow-x-auto px-3 pb-2 lg:mt-8 lg:flex-1 lg:flex-col lg:px-0">
            {destinations.map(({ to, label }) => (
                <NavLink
                    key={to}
                    to={to}
                    end
                    className={({ isActive }) => `shrink-0 whitespace-nowrap rounded-lg px-3 py-2.5 text-sm font-medium focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo-300 ${isActive ? 'bg-[#353943] text-white' : 'text-[#A7ADBB] hover:bg-[#2A2E38] hover:text-white'}`}
                >
                    {label}
                </NavLink>
            ))}
        </nav>
    )
}

function WorkspaceBrand() {
    return (
        <Link to="/employee" className="flex items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-indigo-300">
            <span aria-hidden="true" className="grid size-8 place-items-center rounded-lg bg-indigo-500 font-bold text-white">O</span>
            <span className="font-semibold tracking-tight">OnboardIQ</span>
        </Link>
    )
}

export default function EmployeeLayout() {
    const { user, logout } = useAuth()
    const [signingOut, setSigningOut] = useState(false)
    const { pathname } = useLocation()
    const mainRef = useRef<HTMLElement>(null)

    useEffect(() => {
        mainRef.current?.scrollTo({ top: 0 })
    }, [pathname])

    async function signOut() {
        if (signingOut) return
        setSigningOut(true)
        try {
            await logout()
        } catch {
            // AuthProvider clears the session locally even if the request fails.
        } finally {
            setSigningOut(false)
        }
    }

    const signOutButton = (
        <button
            type="button"
            onClick={() => void signOut()}
            disabled={signingOut}
            className="shrink-0 rounded-lg border border-[#353943] px-3 py-2 text-sm text-[#D4D8E1] hover:bg-[#2A2E38] disabled:opacity-60"
        >
            {signingOut ? 'Signing out…' : 'Sign out'}
        </button>
    )

    return (
        <div className="flex h-dvh flex-col overflow-hidden bg-[#17191F] text-[#F1F3F8] lg:flex-row">
            <aside aria-label="Employee sidebar" className="hidden w-64 shrink-0 flex-col border-r border-[#353943] bg-[#20232B] p-5 lg:flex">
                <WorkspaceBrand />
                <p className="mt-1 pl-11 text-xs text-[#A7ADBB]">Employee workspace</p>
                <EmployeeNavigation />
                <div className="mt-auto border-t border-[#353943] pt-4">
                    <p className="mb-3 truncate text-sm text-[#D4D8E1]">{user?.email}</p>
                    {signOutButton}
                </div>
            </aside>
            <header className="shrink-0 border-b border-[#353943] bg-[#20232B] lg:hidden">
                <div className="flex items-center justify-between gap-3 px-4 py-2">
                    <WorkspaceBrand />
                    {signOutButton}
                </div>
                <EmployeeNavigation />
            </header>
            <main
                ref={mainRef}
                className="min-h-0 min-w-0 flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8"
            >
                <div className="mx-auto max-w-5xl">
                    <Outlet key={user?.id} />
                </div>
            </main>
        </div>
    )
}
