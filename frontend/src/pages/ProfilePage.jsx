import { useEffect, useState } from 'react'
import { Save, Shield, UserCheck } from 'lucide-react'
import {
  ROLE_META,
  ROLES,
  SUGGESTED_REGIONS,
  VOLUNTEER_AVAILABILITY,
} from '../data/constants'
import { validateDisplayName, validateRegion } from '../data/validators'
import { useWarmSignal } from '../context/WarmSignalContext'
import { AlertBanner } from '../components/ui/AlertBanner'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { StatusBadge } from '../components/ui/StatusBadge'

export function ProfilePage() {
  const { currentUser, updateProfile } = useWarmSignal()

  const [displayName, setDisplayName] = useState(currentUser?.displayName ?? '')
  const [region, setRegion] = useState(currentUser?.region ?? '')
  const [availability, setAvailability] = useState(
    currentUser?.availability ?? VOLUNTEER_AVAILABILITY.AVAILABLE
  )
  const [error, setError] = useState('')

  useEffect(() => {
    if (currentUser) {
      setDisplayName(currentUser.displayName)
      setRegion(currentUser.region)
      setAvailability(currentUser.availability ?? VOLUNTEER_AVAILABILITY.AVAILABLE)
      setError('')
    }
  }, [currentUser])

  if (!currentUser) return null

  const isVolunteer = currentUser.role === ROLES.VOLUNTEER
  const isLockedVolunteer = isVolunteer && Boolean(currentUser.currentAssignmentId)

  const handleSubmit = (e) => {
    e.preventDefault()
    setError('')
    const nameErr = validateDisplayName(displayName)
    const regErr = validateRegion(region)
    if (nameErr || regErr) {
      setError(nameErr || regErr)
      return
    }

    const res = updateProfile({
      displayName,
      region: region.trim().toUpperCase(),
      availability: isVolunteer && !isLockedVolunteer ? availability : undefined,
    })
    if (!res.ok) {
      setError(`${res.errorCode}: ${res.message}`)
    }
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#1C2430]">Profile & Settings</h1>
        <p className="text-sm text-stone-600 mt-1">
          Inspect your Cognito-mapped role attributes and update your display name, region, or volunteer availability.
        </p>
      </div>

      {/* Identity Card (Read-only server attributes) */}
      <Card>
        <CardHeader
          title="Identity & Role Boundaries"
          subtitle="Role, organisationId, and coordinator membership are server-enforced"
        />
        <CardBody className="grid sm:grid-cols-2 gap-4 text-sm">
          <div>
            <p className="text-xs font-semibold text-stone-500">User ID (`sub`)</p>
            <p className="font-mono text-xs text-[#1C2430] mt-0.5">{currentUser.userId}</p>
          </div>
          <div>
            <p className="text-xs font-semibold text-stone-500">Assigned Role</p>
            <div className="flex items-center gap-2 mt-0.5">
              <span className="font-semibold text-[#1C2430]">
                {ROLE_META[currentUser.role].label}
              </span>
              {currentUser.membershipRole && (
                <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-900 text-xs font-semibold">
                  {currentUser.membershipRole}
                </span>
              )}
            </div>
          </div>
          {currentUser.organisationId && (
            <div>
              <p className="text-xs font-semibold text-stone-500">Organisation ID</p>
              <p className="font-mono text-xs text-[#1C2430] mt-0.5">
                {currentUser.organisationId}
              </p>
            </div>
          )}
          {isVolunteer && (
            <div>
              <p className="text-xs font-semibold text-stone-500">Current Availability</p>
              <div className="mt-1">
                <StatusBadge status={currentUser.availability} />
              </div>
            </div>
          )}
        </CardBody>
      </Card>

      {/* Editable Profile Form */}
      <Card>
        <CardHeader title="Editable Profile Preferences" subtitle="Simulates `PUT /profiles/me`" />
        <CardBody className="space-y-4">
          {error && <AlertBanner variant="error">{error}</AlertBanner>}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="prof-name" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                Display Name (1–80 chars)
              </label>
              <input
                id="prof-name"
                type="text"
                maxLength={80}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-600"
              />
            </div>

            <div>
              <label htmlFor="prof-region" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                Region Code
              </label>
              <input
                id="prof-region"
                type="text"
                list="prof-regions"
                value={region}
                onChange={(e) => setRegion(e.target.value.toUpperCase())}
                className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm font-mono uppercase focus:outline-none focus:ring-2 focus:ring-amber-600"
              />
              <datalist id="prof-regions">
                {SUGGESTED_REGIONS.map((r) => (
                  <option key={r} value={r} />
                ))}
              </datalist>
            </div>

            {isVolunteer && (
              <div className="rounded-xl border border-stone-200 bg-[#FAF8F5] p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-[#1C2430] flex items-center gap-2">
                    <UserCheck className="h-4 w-4 text-[#0F5E59]" aria-hidden="true" />
                    Volunteer Availability
                  </span>
                  {isLockedVolunteer && (
                    <span className="text-xs font-mono text-amber-800 bg-amber-100 px-2 py-0.5 rounded">
                      Locked by {currentUser.currentAssignmentId}
                    </span>
                  )}
                </div>

                {isLockedVolunteer ? (
                  <p className="text-xs text-stone-600">
                    You currently have an active offer or assignment (`{currentUser.availability}`). Availability cannot be changed until you accept/complete or decline/expire it (`409 ILLEGAL_TRANSITION`).
                  </p>
                ) : (
                  <div className="flex gap-3">
                    {[VOLUNTEER_AVAILABILITY.AVAILABLE, VOLUNTEER_AVAILABILITY.UNAVAILABLE].map(
                      (opt) => (
                        <button
                          key={opt}
                          type="button"
                          onClick={() => setAvailability(opt)}
                          className={`px-3.5 py-2 rounded-xl text-xs font-semibold border cursor-pointer ${
                            availability === opt
                              ? 'bg-[#0F5E59] text-white border-[#0F5E59]'
                              : 'bg-white text-stone-700 border-stone-300 hover:bg-stone-50'
                          }`}
                        >
                          {opt}
                        </button>
                      )
                    )}
                  </div>
                )}
              </div>
            )}

            <div className="flex items-center justify-between gap-4 pt-2">
              <div className="flex items-center gap-1.5 text-xs text-stone-500">
                <Shield className="h-3.5 w-3.5" aria-hidden="true" />
                <span>No phone numbers or street addresses stored in MVP tables.</span>
              </div>
              <Button type="submit">
                <Save className="h-4 w-4" aria-hidden="true" />
                Save Changes
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>
    </div>
  )
}
