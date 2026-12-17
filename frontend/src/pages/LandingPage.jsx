import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  Flame,
  PackageCheck,
  ShieldCheck,
  Truck,
  UserCheck,
} from 'lucide-react'
import { ROLE_META, ROLES } from '../data/constants'
import { useWarmSignal } from '../context/WarmSignalContext'
import { Button } from '../components/ui/Button'

export function LandingPage() {
  const { currentUser, signInWithPersona } = useWarmSignal()
  const navigate = useNavigate()

  const enterAsPersona = (userId, role) => {
    signInWithPersona(userId)
    navigate(ROLE_META[role].homePath)
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] text-[#1C2430] flex flex-col">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-[#FAF8F5]/90 backdrop-blur border-b border-stone-200/80">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-[#1C2430] flex items-center justify-center shadow-sm">
              <Flame className="h-5 w-5 text-amber-400" aria-hidden="true" />
            </div>
            <div>
              <span className="font-display font-bold text-lg tracking-tight text-[#1C2430]">
                WarmSignal
              </span>
              <span className="hidden sm:inline-block ml-2 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-900">
                Winter Aid MVP
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-2.5">
            {currentUser ? (
              <Button onClick={() => navigate(ROLE_META[currentUser.role].homePath)} size="sm">
                Open {ROLE_META[currentUser.role].label} Workspace
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            ) : (
              <>
                <Link
                  to="/login"
                  className="px-3.5 py-2 text-sm font-semibold text-stone-700 hover:text-[#1C2430] rounded-xl hover:bg-stone-100 transition-colors"
                >
                  Sign in
                </Link>
                <Button onClick={() => navigate('/register')} size="sm">
                  Register
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="relative overflow-hidden border-b border-stone-200/80 bg-gradient-to-b from-[#FFFDF9] via-[#FAF6EE] to-[#FAF8F5]">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-20 grid lg:grid-cols-12 gap-10 items-center">
            <div className="lg:col-span-7 space-y-6">
              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-amber-100/80 border border-amber-200 text-amber-950 text-xs font-semibold">
                <ShieldCheck className="h-4 w-4 text-[#C25E00]" aria-hidden="true" />
                AWS Winter Hacks 2026 · Serverless Emergency Coordination
              </div>

              <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-[#1C2430] leading-[1.12]">
                Winter relief that never{' '}
                <span className="text-[#C25E00]">double-books stock</span> or drops a delivery.
              </h1>

              <p className="text-base sm:text-lg text-stone-600 leading-relaxed max-w-2xl">
                WarmSignal connects shelters and requesters with verified organisations and regional
                volunteers. Proposals match by region and item type, coordinator approval reserves
                inventory once, and volunteer offers run on strict 15-minute windows with a
                three-attempt audit trail.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Button size="lg" onClick={() => enterAsPersona('org-wrb-01', ROLES.ORGANISATION)}>
                  Try Organisation Coordinator
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  onClick={() => enterAsPersona('req-asha-01', ROLES.REQUESTER)}
                >
                  Try Requester View
                </Button>
                <Button
                  size="lg"
                  variant="ghost"
                  onClick={() => enterAsPersona('vol-rohan-01', ROLES.VOLUNTEER)}
                >
                  Try Volunteer View
                </Button>
              </div>

              <p className="text-xs text-stone-500">
                Interactive demo workspace using fictional records in local state. No live Cognito
                sign-in or AWS API calls are connected in this milestone.
              </p>
            </div>

            {/* Right Workflow Card */}
            <div className="lg:col-span-5">
              <div className="bg-white border border-stone-200 rounded-3xl p-6 shadow-[0_10px_30px_-10px_rgba(28,36,48,0.1)] space-y-4">
                <div className="flex items-center justify-between border-b border-stone-100 pb-3">
                  <span className="text-xs font-bold uppercase tracking-wider text-stone-500">
                    Approved MVP Safeguards
                  </span>
                  <span className="px-2 py-0.5 rounded-md bg-teal-50 text-teal-800 text-[11px] font-mono font-semibold">
                    ap-south-1
                  </span>
                </div>

                <ul className="space-y-3.5 text-sm">
                  <li className="flex items-start gap-3">
                    <span className="h-7 w-7 rounded-xl bg-amber-50 border border-amber-200 text-[#C25E00] flex items-center justify-center shrink-0 font-bold text-xs">
                      1
                    </span>
                    <div>
                      <p className="font-semibold text-[#1C2430]">Proposal First, Zero Reservation</p>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Matcher selects highest unreserved stock by region and item type. Inventory stays untouched until coordinator approval.
                      </p>
                    </div>
                  </li>
                  <li className="flex items-start gap-3">
                    <span className="h-7 w-7 rounded-xl bg-teal-50 border border-teal-200 text-[#0F5E59] flex items-center justify-center shrink-0 font-bold text-xs">
                      2
                    </span>
                    <div>
                      <p className="font-semibold text-[#1C2430]">Allocation ≠ Assignment</p>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Coordinator approval commits stock once (`ALLOCATED`). Volunteer dispatch runs separately so missing drivers never roll back stock.
                      </p>
                    </div>
                  </li>
                  <li className="flex items-start gap-3">
                    <span className="h-7 w-7 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-700 flex items-center justify-center shrink-0 font-bold text-xs">
                      3
                    </span>
                    <div>
                      <p className="font-semibold text-[#1C2430]">15-Min Window & 3-Attempt Cap</p>
                      <p className="text-xs text-stone-500 mt-0.5">
                        Offers expire at 15 minutes. After 3 failed attempts, `ATTEMPT_LIMIT` stops automation and hands control to the coordinator.
                      </p>
                    </div>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* Three Roles Section */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-14 space-y-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold text-[#1C2430]">Three Dedicated Role Experiences</h2>
            <p className="mt-2 text-sm text-stone-600">
              Each Cognito group sees only its own actions and boundaries. Explore any workspace below with fictional demo data.
            </p>
          </div>

          <div className="grid md:grid-cols-3 gap-5">
            <div className="bg-white border border-stone-200 rounded-2xl p-6 flex flex-col justify-between gap-5">
              <div className="space-y-3">
                <div className="h-10 w-10 rounded-xl bg-sky-50 border border-sky-200 text-sky-800 flex items-center justify-center">
                  <UserCheck className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-bold">Requester</h3>
                <p className="text-sm text-stone-600 leading-relaxed">
                  Submit winter requests for blankets, warm clothing, or food packs (1–100 units), view proposal matches, cancel while OPEN, and inspect delivery progress.
                </p>
              </div>
              <Button
                variant="outline"
                onClick={() => enterAsPersona('req-asha-01', ROLES.REQUESTER)}
                className="w-full"
              >
                Enter as Asha Shelter Collective
              </Button>
            </div>

            <div className="bg-white border border-amber-200 rounded-2xl p-6 flex flex-col justify-between gap-5 ring-1 ring-amber-100">
              <div className="space-y-3">
                <div className="h-10 w-10 rounded-xl bg-amber-50 border border-amber-200 text-[#C25E00] flex items-center justify-center">
                  <Building2 className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-bold">Organisation Coordinator</h3>
                <p className="text-sm text-stone-600 leading-relaxed">
                  Manage regional inventory deltas, approve or dismiss match proposals, assign eligible volunteers on blockages, inspect 3-attempt trails, and release reservations.
                </p>
              </div>
              <Button
                onClick={() => enterAsPersona('org-wrb-01', ROLES.ORGANISATION)}
                className="w-full"
              >
                Enter as Winter Relief Bhopal
              </Button>
            </div>

            <div className="bg-white border border-stone-200 rounded-2xl p-6 flex flex-col justify-between gap-5">
              <div className="space-y-3">
                <div className="h-10 w-10 rounded-xl bg-teal-50 border border-teal-200 text-[#0F5E59] flex items-center justify-center">
                  <Truck className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-bold">Volunteer</h3>
                <p className="text-sm text-stone-600 leading-relaxed">
                  Respond to 15-minute delivery offers before deadline, accept or decline assignments, optionally mark transit, complete deliveries, and control availability.
                </p>
              </div>
              <Button
                variant="secondary"
                onClick={() => enterAsPersona('vol-rohan-01', ROLES.VOLUNTEER)}
                className="w-full"
              >
                Enter as Rohan Verma
              </Button>
            </div>
          </div>

          {/* Workflow Guarantees Strip */}
          <div className="grid sm:grid-cols-3 gap-4 pt-4">
            <div className="rounded-2xl bg-white border border-stone-200 p-4 flex items-center gap-3">
              <PackageCheck className="h-5 w-5 text-[#0F5E59] shrink-0" aria-hidden="true" />
              <div className="text-xs">
                <p className="font-bold text-[#1C2430]">Atomic Stock Protection</p>
                <p className="text-stone-500">Available vs. reserved quantities stay separated</p>
              </div>
            </div>
            <div className="rounded-2xl bg-white border border-stone-200 p-4 flex items-center gap-3">
              <Clock className="h-5 w-5 text-[#C25E00] shrink-0" aria-hidden="true" />
              <div className="text-xs">
                <p className="font-bold text-[#1C2430]">15-Minute Offer Deadlines</p>
                <p className="text-stone-500">Server-side `expiresAt` enforced on accept</p>
              </div>
            </div>
            <div className="rounded-2xl bg-white border border-stone-200 p-4 flex items-center gap-3">
              <CheckCircle2 className="h-5 w-5 text-indigo-700 shrink-0" aria-hidden="true" />
              <div className="text-xs">
                <p className="font-bold text-[#1C2430]">Auditable Attempt History</p>
                <p className="text-stone-500">Every offer attempt preserved up to 3 max</p>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-stone-200 bg-white py-6 px-4 sm:px-6 lg:px-8">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-stone-500">
          <p>WarmSignal MVP · AWS Winter Hacks 2026 · Fictional demonstration dataset only</p>
          <div className="flex items-center gap-4">
            <Link to="/login" className="hover:text-[#1C2430] font-medium">
              Sign in (UI)
            </Link>
            <Link to="/register" className="hover:text-[#1C2430] font-medium">
              Register (UI)
            </Link>
          </div>
        </div>
      </footer>
    </div>
  )
}
