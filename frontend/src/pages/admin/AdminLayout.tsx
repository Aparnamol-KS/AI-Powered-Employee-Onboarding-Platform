import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../components/auth/useAuth'
import AdminOverview, { type OverviewView } from './AdminOverview'
import AdminKnowledgeAssistant from './AdminKnowledgeAssistant'
import Invitations from './Invitations'
import EmployeeManagement from './EmployeeManagement'
import OnboardingPlanManagement from './OnboardingPlanManagement'
import CompanyDocuments from './CompanyDocuments'


export default function AdminLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const showingInvitations = location.pathname.startsWith('/admin/invitations')
  const showingEmployeeManagement = location.pathname.startsWith('/admin/employee-management')
  const showingPlanManagement = location.pathname.startsWith('/admin/onboarding-plans')
  const showingCompanyDocuments = location.pathname.startsWith('/admin/company-documents')
  const [overviewView, setOverviewView] = useState<OverviewView>('employees')
  const [showKnowledge, setShowKnowledge] = useState(false)
  const [signingOut, setSigningOut] = useState(false)

  function openOverview() {
    setOverviewView('employees')
    setShowKnowledge(false)
    navigate('/admin')
  }

  function openKnowledge() {
    setShowKnowledge(true)
    navigate('/admin')
  }

  async function handleSignOut() {
    if (signingOut) return
    setSigningOut(true)
    try {
      await logout()
    } catch {
      // AuthContext clears local authentication state even if the request fails.
    } finally {
      navigate('/login', { replace: true })
      setSigningOut(false)
    }
  }

  const navItemClass = (active: boolean) => (
    `flex shrink-0 items-center rounded-lg px-3 py-2.5 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 ${active ? 'bg-[#353943] text-white' : 'text-[#A7ADBB] hover:bg-[#2A2E38] hover:text-white'}`
  )
  const showingWorkspaceHome = !showingInvitations && !showingEmployeeManagement && !showingPlanManagement && !showingCompanyDocuments
  const overviewActive = showingWorkspaceHome && !showKnowledge
  const knowledgeActive = showingWorkspaceHome && showKnowledge

  return (
    <div className="app-shell flex flex-col overflow-hidden bg-[#17191F] text-[#F1F3F8] lg:flex-row">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-[#353943] bg-[#20232B] p-5 lg:flex" aria-label="Admin sidebar">
        <a href="#top" className="flex items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-indigo-400">
          <span className="grid size-8 place-items-center rounded-lg bg-indigo-500 text-base font-bold text-white" aria-hidden="true">O</span>
          <span className="text-base font-semibold tracking-tight">OnboardIQ</span>
        </a>
        <p className="mt-1 pl-11 text-xs text-[#858C9A]">Admin workspace</p>
        <nav aria-label="Admin navigation" className="mt-8 flex flex-1 flex-col gap-1">
          <button type="button" aria-pressed={overviewActive} onClick={openOverview} className={navItemClass(overviewActive)}>Overview</button>
          <button type="button" aria-pressed={showingEmployeeManagement} onClick={() => navigate('/admin/employee-management')} className={navItemClass(showingEmployeeManagement)}>Employees</button>
          <button type="button" aria-pressed={knowledgeActive} onClick={openKnowledge} className={navItemClass(knowledgeActive)}>Knowledge Assistant</button>
          <button type="button" aria-pressed={showingInvitations} onClick={() => navigate('/admin/invitations')} className={navItemClass(showingInvitations)}>Invitations</button>
          <button type="button" aria-pressed={showingPlanManagement} onClick={() => navigate('/admin/onboarding-plans')} className={navItemClass(showingPlanManagement)}>Onboarding Plans</button>
          <button type="button" aria-pressed={showingCompanyDocuments} onClick={() => navigate('/admin/company-documents')} className={navItemClass(showingCompanyDocuments)}>Company Documents</button>
        </nav>
        <div className="mt-auto border-t border-[#353943] pt-4">
          <p className="truncate text-sm font-medium text-[#F1F3F8]">{user?.email ?? 'Administrator'}</p>
          <p className="mt-1 text-xs capitalize text-[#858C9A]">{user?.role ?? 'admin'}</p>
          <button type="button" onClick={() => void handleSignOut()} disabled={signingOut} className="mt-4 w-full rounded-lg px-3 py-2 text-left text-sm text-[#A7ADBB] hover:bg-[#2A2E38] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 disabled:opacity-60">
            {signingOut ? 'Signing out...' : 'Sign Out'}
          </button>
        </div>
      </aside>

      <header className="shrink-0 border-b border-[#353943] bg-[#20232B] lg:hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-2">
          <a href="#top" className="flex items-center gap-2 rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-indigo-400 sm:gap-3">
            <span className="grid size-8 place-items-center rounded-lg bg-indigo-500 text-base font-bold text-white" aria-hidden="true">O</span>
            <span className="text-base font-semibold tracking-tight">OnboardIQ</span>
          </a>
          <button type="button" onClick={() => void handleSignOut()} disabled={signingOut} className="shrink-0 rounded-lg border border-[#353943] px-3 py-2 text-xs font-medium text-[#D4D8E1] hover:bg-[#2A2E38] disabled:opacity-60">{signingOut ? 'Signing out...' : 'Sign Out'}</button>
        </div>
        <nav aria-label="Admin navigation" className="flex gap-1 overflow-x-auto px-3 pb-2">
          <button type="button" aria-pressed={overviewActive} onClick={openOverview} className={navItemClass(overviewActive)}>Overview</button>
          <button type="button" aria-pressed={showingEmployeeManagement} onClick={() => navigate('/admin/employee-management')} className={navItemClass(showingEmployeeManagement)}>Employees</button>
          <button type="button" aria-pressed={knowledgeActive} onClick={openKnowledge} className={navItemClass(knowledgeActive)}>Assistant</button>
          <button type="button" aria-pressed={showingInvitations} onClick={() => navigate('/admin/invitations')} className={navItemClass(showingInvitations)}>Invitations</button>
          <button type="button" aria-pressed={showingPlanManagement} onClick={() => navigate('/admin/onboarding-plans')} className={navItemClass(showingPlanManagement)}>Onboarding Plans</button>
          <button type="button" aria-pressed={showingCompanyDocuments} onClick={() => navigate('/admin/company-documents')} className={navItemClass(showingCompanyDocuments)}>Documents</button>
        </nav>
      </header>

      <main id="top" className="mx-auto flex min-h-0 w-full min-w-0 flex-1 flex-col overflow-hidden px-4 py-3 sm:px-6 sm:py-4 lg:ml-64">
        {showingCompanyDocuments ? (
          <CompanyDocuments />
        ) : showingInvitations ? (
          <Invitations />
        ) : showingEmployeeManagement ? (
          <EmployeeManagement />
        ) : showingPlanManagement ? (
          <OnboardingPlanManagement />
        ) : null}
        <AdminOverview active={overviewActive} view={overviewView} onViewChange={setOverviewView} />
        <AdminKnowledgeAssistant active={knowledgeActive} />
      </main>
    </div>
  )
}
