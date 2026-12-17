import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Flame, UserPlus } from 'lucide-react'
import { ROLE_META, ROLES, SUGGESTED_REGIONS } from '../data/constants'
import { validateDisplayName, validateRegion } from '../data/validators'
import { useWarmSignal } from '../context/WarmSignalContext'
import { AlertBanner } from '../components/ui/AlertBanner'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'

export function RegisterPage() {
  const { registerDemoAccount } = useWarmSignal()
  const navigate = useNavigate()

  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState(ROLES.REQUESTER)
  const [region, setRegion] = useState('BHOPAL')
  const [error, setError] = useState('')

  const handleSubmit = (e) => {
    e.preventDefault()
    setError('')

    const nameErr = validateDisplayName(displayName)
    if (nameErr) {
      setError(nameErr)
      return
    }
    if (!email.trim() || !email.includes('@')) {
      setError('Enter a valid email address.')
      return
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters for Cognito policy preview.')
      return
    }
    const regionErr = validateRegion(region)
    if (regionErr) {
      setError(regionErr)
      return
    }

    const res = registerDemoAccount({ displayName, email, role, region })
    if (!res.ok) {
      setError(res.message)
      return
    }
    navigate(ROLE_META[res.profile.role].homePath)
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
          <Link to="/login" className="text-sm font-semibold text-[#C25E00] hover:text-[#A64F00]">
            Already have a demo profile? Sign in
          </Link>
        </div>
      </header>

      <main className="flex-1 max-w-xl w-full mx-auto px-4 sm:px-6 py-10">
        <Card>
          <CardHeader
            title="Create a WarmSignal Account"
            subtitle="One account belongs to exactly one role group: Requester, Organisation, or Volunteer"
          />
          <CardBody className="space-y-5">
            <AlertBanner variant="info" title="MVP Registration Rules">
              In production, Cognito requires email verification and assigns one group per user. Organisation accounts bootstrap a new `organisationId` with `coordinator` role.
            </AlertBanner>

            {error && <AlertBanner variant="error">{error}</AlertBanner>}

            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div>
                <label htmlFor="reg-role" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Account Role
                </label>
                <select
                  id="reg-role"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-amber-600"
                >
                  <option value={ROLES.REQUESTER}>Requester (Shelter / Aid Seeker)</option>
                  <option value={ROLES.ORGANISATION}>Organisation (Inventory + Coordinator)</option>
                  <option value={ROLES.VOLUNTEER}>Volunteer (Regional Delivery)</option>
                </select>
              </div>

              <div>
                <label htmlFor="reg-name" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Display Name
                </label>
                <input
                  id="reg-name"
                  type="text"
                  maxLength={80}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="e.g. Seva Winter Aid"
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-600"
                  required
                />
                <p className="mt-1 text-xs text-stone-500">1–80 characters. Fictional names only for demo.</p>
              </div>

              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="reg-region" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                    Region Code
                  </label>
                  <input
                    id="reg-region"
                    type="text"
                    list="suggested-regions"
                    value={region}
                    onChange={(e) => setRegion(e.target.value.toUpperCase())}
                    placeholder="BHOPAL"
                    className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm font-mono uppercase focus:outline-none focus:ring-2 focus:ring-amber-600"
                    required
                  />
                  <datalist id="suggested-regions">
                    {SUGGESTED_REGIONS.map((r) => (
                      <option key={r} value={r} />
                    ))}
                  </datalist>
                </div>

                <div>
                  <label htmlFor="reg-email" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                    Email
                  </label>
                  <input
                    id="reg-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="demo@example.org"
                    className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-600"
                    required
                  />
                </div>
              </div>

              <div>
                <label htmlFor="reg-password" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Password
                </label>
                <input
                  id="reg-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="8+ characters (UI preview only)"
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-600"
                  required
                />
              </div>

              <Button type="submit" className="w-full" size="lg">
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                Create Demo Profile & Enter Workspace
              </Button>
            </form>
          </CardBody>
        </Card>
      </main>
    </div>
  )
}
