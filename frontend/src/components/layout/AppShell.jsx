import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Building2,
  ClipboardCheck,
  Flame,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  PlusCircle,
  RefreshCw,
  Settings,
  ShieldCheck,
  Truck,
  UserCheck,
  X,
} from 'lucide-react'
import { ROLE_META, ROLES } from '../../data/constants'
import { useWarmSignal } from '../../context/WarmSignalContext'

export const NAV_ITEMS_BY_ROLE = {
  [ROLES.REQUESTER]: [
    { to: '/requester', label: 'Requester Dashboard', icon: LayoutDashboard, end: true },
    { to: '/requester/new', label: 'Create Request', icon: PlusCircle },
    { to: '/requester/requests', label: 'Request History', icon: History },
    { to: '/profile', label: 'Profile & Settings', icon: Settings },
  ],
  [ROLES.ORGANISATION]: [
    { to: '/organisation', label: 'Organisation Overview', icon: LayoutDashboard, end: true },
    { to: '/organisation/proposals', label: 'Incoming & Approvals', icon: ClipboardCheck },
    { to: '/organisation/inventory', label: 'Inventory Management', icon: Package },
    { to: '/organisation/dispatch', label: 'Dispatch & Interventions', icon: ShieldCheck },
    { to: '/profile', label: 'Profile & Settings', icon: Settings },
  ],
  [ROLES.VOLUNTEER]: [
    { to: '/volunteer', label: 'Volunteer Dashboard', icon: LayoutDashboard, end: true },
    { to: '/volunteer/offers', label: 'Delivery Offers', icon: Truck },
    { to: '/volunteer/deliveries', label: 'Delivery History', icon: History },
    { to: '/profile', label: 'Profile & Settings', icon: Settings },
  ],
}

const ROLE_ICON = {
  [ROLES.REQUESTER]: UserCheck,
  [ROLES.ORGANISATION]: Building2,
  [ROLES.VOLUNTEER]: Truck,
}

export function AppShell() {
  const { store, currentUser, signInWithPersona, signOut, resetDemoData, toast, dismissToast } =
    useWarmSignal()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const navigate = useNavigate()

  if (!currentUser) return null

  const navItems = NAV_ITEMS_BY_ROLE[currentUser.role] ?? []
  const RoleIcon = ROLE_ICON[currentUser.role] ?? UserCheck
  const roleMeta = ROLE_META[currentUser.role]

  const demoPersonas = [
    store.profiles.find((p) => p.userId === 'req-asha-01'),
    store.profiles.find((p) => p.userId === 'org-wrb-01'),
    store.profiles.find((p) => p.userId === 'vol-rohan-01'),
    store.profiles.find((p) => p.userId === 'vol-meera-02'),
  ].filter(Boolean)

  const handlePersonaSwitch = (persona) => {
    signInWithPersona(persona.userId)
    setMobileMenuOpen(false)
    navigate(ROLE_META[persona.role].homePath)
  }

  const handleSignOut = () => {
    signOut()
    navigate('/login')
  }

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#1C2430] text-stone-100">
      {/* Brand */}
      <div className="px-5 py-5 border-b border-white/10 flex items-center justify-between">
        <NavLink
          to="/"
          onClick={() => setMobileMenuOpen(false)}
          className="flex items-center gap-2.5 group"
        >
          <div className="h-9 w-9 rounded-xl bg-[#C25E00] flex items-center justify-center shadow-sm">
            <Flame className="h-5 w-5 text-amber-100" aria-hidden="true" />
          </div>
          <div>
            <span className="font-display font-bold text-base tracking-tight text-white block">
              WarmSignal
            </span>
            <span className="text-[11px] text-amber-300/90 font-medium block">
              Winter Aid MVP · Demo
            </span>
          </div>
        </NavLink>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="lg:hidden p-1.5 rounded-lg text-stone-400 hover:text-white hover:bg-white/10"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Signed-in Role Summary */}
      <div className="px-4 py-4 border-b border-white/10">
        <div className="rounded-xl bg-white/5 border border-white/10 p-3">
          <div className="flex items-center gap-2 text-amber-300 text-xs font-semibold">
            <RoleIcon className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{roleMeta?.label}</span>
            {currentUser.membershipRole === 'coordinator' && (
              <span className="ml-auto px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-200 text-[10px] uppercase tracking-wide">
                Coordinator
              </span>
            )}
          </div>
          <p className="mt-1.5 text-sm font-semibold text-white truncate">
            {currentUser.displayName}
          </p>
          <div className="mt-1 flex items-center gap-2 text-[11px] text-stone-400 font-mono">
            <span>{currentUser.region}</span>
            {currentUser.organisationId && <span>· {currentUser.organisationId}</span>}
          </div>
        </div>
      </div>

      {/* Role-specific navigation */}
      <nav aria-label={`${roleMeta?.label} navigation`} className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {navItems.map((item) => {
          const Icon = item.icon
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-[#C25E00] text-white shadow-sm'
                    : 'text-stone-300 hover:bg-white/8 hover:text-white'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{item.label}</span>
            </NavLink>
          )
        })}
      </nav>

      {/* Demo Persona Switcher */}
      <div className="px-4 py-4 border-t border-white/10 space-y-3 bg-black/15">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-400 mb-2">
            Switch Demo Role
          </p>
          <div className="grid grid-cols-1 gap-1.5">
            {demoPersonas.map((persona) => {
              const active = persona.userId === currentUser.userId
              return (
                <button
                  key={persona.userId}
                  type="button"
                  onClick={() => handlePersonaSwitch(persona)}
                  className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs transition-colors flex items-center justify-between cursor-pointer ${
                    active
                      ? 'bg-amber-500/20 text-amber-200 border border-amber-400/40 font-semibold'
                      : 'text-stone-300 hover:bg-white/8 border border-transparent'
                  }`}
                >
                  <span className="truncate">{persona.displayName}</span>
                  <span className="text-[10px] font-mono text-stone-400 ml-2 shrink-0">
                    {persona.role === ROLES.ORGANISATION
                      ? 'ORG'
                      : persona.role === ROLES.VOLUNTEER
                      ? 'VOL'
                      : 'REQ'}
                  </span>
                </button>
              )
            })}
          </div>
        </div>

        <div className="flex items-center gap-2 pt-1">
          <button
            type="button"
            onClick={resetDemoData}
            className="flex-1 inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-stone-300 hover:text-white hover:bg-white/10 border border-white/10 cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset Demo
          </button>
          <button
            type="button"
            onClick={handleSignOut}
            className="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-stone-300 hover:text-white hover:bg-white/10 border border-white/10 cursor-pointer"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            Sign out
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen flex bg-[#FAF8F5]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-72 shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative w-72 max-w-[85vw] h-full z-10">{sidebarContent}</div>
        </div>
      )}

      {/* Main workspace */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Context Header */}
        <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-stone-200 px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-xl border border-stone-200 text-stone-700 hover:bg-stone-100"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-amber-700">
                  {roleMeta?.label} Workspace
                </span>
                <span className="hidden sm:inline-block text-stone-300">·</span>
                <span className="hidden sm:inline-block text-xs font-mono text-stone-500">
                  Region: {currentUser.region}
                </span>
              </div>
              <p className="text-xs text-stone-500 truncate">
                Fictional demo state · Local browser simulation (no Cognito/API calls yet)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-xs font-semibold">
              <span className="h-1.5 w-1.5 rounded-full bg-amber-600" />
              Demo Sandbox
            </span>
          </div>
        </header>

        {/* Global Feedback Toast */}
        {toast && (
          <div className="px-4 sm:px-6 lg:px-8 pt-4">
            <div
              role="status"
              className={`rounded-xl border px-4 py-3 flex items-start justify-between gap-3 text-sm shadow-sm ${
                toast.type === 'success'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-950'
                  : toast.type === 'warning'
                  ? 'bg-amber-50 border-amber-200 text-amber-950'
                  : 'bg-sky-50 border-sky-200 text-sky-950'
              }`}
            >
              <div>
                <p className="font-semibold">{toast.title}</p>
                {toast.detail && <p className="text-xs opacity-90 mt-0.5">{toast.detail}</p>}
              </div>
              <button
                type="button"
                onClick={dismissToast}
                className="text-xs font-semibold opacity-70 hover:opacity-100 cursor-pointer"
                aria-label="Dismiss notification"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-6xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
