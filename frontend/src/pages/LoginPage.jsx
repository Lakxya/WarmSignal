import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Flame, Info, KeyRound } from 'lucide-react'
import { ROLE_META, ROLES } from '../data/constants'
import { useWarmSignal } from '../context/WarmSignalContext'
import { AlertBanner } from '../components/ui/AlertBanner'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'

export function LoginPage() {
  const { store, signInDemoForm, signInWithPersona } = useWarmSignal()
  const navigate = useNavigate()

  const [email, setEmail] = useState('coordinator.wrb@example.org')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState(ROLES.ORGANISATION)
  const [error, setError] = useState('')

  const demoCards = [
    store.profiles.find((p) => p.userId === 'req-asha-01'),
    store.profiles.find((p) => p.userId === 'org-wrb-01'),
    store.profiles.find((p) => p.userId === 'vol-rohan-01'),
    store.profiles.find((p) => p.userId === 'vol-meera-02'),
  ].filter(Boolean)

  const handleSubmit = (e) => {
    e.preventDefault()
    setError('')
    if (!email.trim() || !email.includes('@')) {
      setError('Enter a valid email address.')
      return
    }
    if (password.length < 6) {
      setError('Enter at least 6 characters for the UI preview password.')
      return
    }
    const res = signInDemoForm({ email, role })
    if (!res.ok) {
      setError(res.message)
      return
    }
    navigate(ROLE_META[res.profile.role].homePath)
  }

  const handlePersona = (persona) => {
    signInWithPersona(persona.userId)
    navigate(ROLE_META[persona.role].homePath)
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] flex flex-col">
      <header className="border-b border-stone-200 bg-white">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-[#1C2430] flex items-center justify-center">
              <Flame className="h-4 w-4 text-amber-400" aria-hidden="true" />
            </div>
            <span className="font-display font-bold text-base text-[#1C2430]">WarmSignal</span>
          </Link>
          <Link
            to="/register"
            className="text-sm font-semibold text-[#C25E00] hover:text-[#A64F00]"
          >
            Create demo account
          </Link>
        </div>
      </header>

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-10 grid lg:grid-cols-12 gap-8 items-start">
        {/* Login Form */}
        <Card className="lg:col-span-6">
          <CardHeader
            title="Sign in to WarmSignal"
            subtitle="UI preview for Amazon Cognito Hosted UI (PKCE + ID Token)"
          />
          <CardBody className="space-y-5">
            <AlertBanner variant="info" title="UI-only authentication">
              Cognito is not connected yet. Submitting enters the local demo workspace without sending credentials.
            </AlertBanner>

            {error && <AlertBanner variant="error">{error}</AlertBanner>}

            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div>
                <label htmlFor="login-email" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Email address
                </label>
                <input
                  id="login-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.org"
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-600 focus:border-amber-600"
                  required
                />
              </div>

              <div>
                <label htmlFor="login-password" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Password
                </label>
                <input
                  id="login-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Demo preview only (6+ characters)"
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-600 focus:border-amber-600"
                  required
                />
              </div>

              <div>
                <label htmlFor="login-role" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Cognito Group (for fallback demo match)
                </label>
                <select
                  id="login-role"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-amber-600"
                >
                  <option value={ROLES.REQUESTER}>Requester</option>
                  <option value={ROLES.ORGANISATION}>Organisation (Coordinator)</option>
                  <option value={ROLES.VOLUNTEER}>Volunteer</option>
                </select>
              </div>

              <Button type="submit" className="w-full" size="lg">
                <KeyRound className="h-4 w-4" aria-hidden="true" />
                Sign in (Demo Session)
              </Button>
            </form>

            <p className="text-xs text-stone-500 text-center">
              Need a new fictional profile?{' '}
              <Link to="/register" className="font-semibold text-[#C25E00] hover:underline">
                Register here
              </Link>
            </p>
          </CardBody>
        </Card>

        {/* Quick Persona Launcher */}
        <div className="lg:col-span-6 space-y-4">
          <div className="flex items-center gap-2 text-sm font-bold text-[#1C2430]">
            <Info className="h-4 w-4 text-[#C25E00]" aria-hidden="true" />
            Instant Fictional Demo Personas
          </div>
          <p className="text-xs text-stone-600">
            Jump straight into any role to test matching, coordinator approval, 15-minute volunteer offers, or 3-attempt intervention.
          </p>

          <div className="space-y-3">
            {demoCards.map((persona) => (
              <div
                key={persona.userId}
                className="bg-white border border-stone-200 rounded-2xl p-4 flex items-center justify-between gap-4 hover:border-amber-300 transition-colors"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-[#1C2430]">{persona.displayName}</span>
                    <span className="px-2 py-0.5 rounded-md bg-stone-100 text-stone-700 text-[11px] font-semibold">
                      {ROLE_META[persona.role].label}
                    </span>
                    {persona.membershipRole === 'coordinator' && (
                      <span className="px-2 py-0.5 rounded-md bg-amber-100 text-amber-900 text-[11px] font-semibold">
                        Coordinator
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-stone-500 font-mono mt-1 truncate">
                    {persona.demoEmail} · Region: {persona.region}
                  </p>
                </div>
                <Button size="sm" variant="outline" onClick={() => handlePersona(persona)}>
                  Enter
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </div>
            ))}
          </div>
        </div>
      </main>
    </div>
  )
}
