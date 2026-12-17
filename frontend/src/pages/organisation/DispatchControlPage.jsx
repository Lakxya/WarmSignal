import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Clock, ShieldCheck, TimerOff } from 'lucide-react'
import {
  BLOCK_REASON,
  DELIVERY_STATUS,
  DISPATCH_STATUS,
  MAX_ASSIGNMENT_ATTEMPTS,
  REQUEST_STATUS,
  ROLES,
  VOLUNTEER_AVAILABILITY,
  getItemTypeMeta,
} from '../../data/constants'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { CountdownBadge } from '../../components/ui/CountdownBadge'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { AttemptAuditTrail } from '../../components/workflow/AttemptAuditTrail'

const DISPATCH_FILTERS = [
  'ALL',
  DISPATCH_STATUS.NEEDS_COORDINATOR,
  DISPATCH_STATUS.ASSIGNING,
  DISPATCH_STATUS.COMPLETED,
  DISPATCH_STATUS.CANCELLED,
]

export function DispatchControlPage() {
  const {
    store,
    currentUser,
    coordinatorAssignVolunteer,
    releaseAllocation,
    completeDelivery,
    simulateOfferExpiry,
  } = useWarmSignal()
  const navigate = useNavigate()

  const [filter, setFilter] = useState('ALL')
  const [volunteerSelection, setVolunteerSelection] = useState({})
  const [errorMsg, setErrorMsg] = useState('')

  const myAllocated = store.requests.filter(
    (r) => r.allocatedOrganisationId === currentUser.organisationId
  )
  const visible =
    filter === 'ALL' ? myAllocated : myAllocated.filter((r) => r.dispatchStatus === filter)

  const handleAssign = (req) => {
    setErrorMsg('')
    const volunteerId = volunteerSelection[req.requestId]
    if (!volunteerId) {
      setErrorMsg('Choose an eligible volunteer before sending an assignment offer.')
      return
    }
    const res = coordinatorAssignVolunteer(req.requestId, volunteerId)
    if (!res.ok) {
      setErrorMsg(`${res.errorCode}: ${res.message}`)
    }
  }

  const handleRelease = (req) => {
    setErrorMsg('')
    const res = releaseAllocation(req.requestId)
    if (!res.ok) {
      setErrorMsg(`${res.errorCode}: ${res.message}`)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#1C2430]">Dispatch & Coordinator Interventions</h1>
        <p className="text-sm text-stone-600 mt-1">
          Monitor volunteer assignment attempts (max 3), resolve `NO_ELIGIBLE_VOLUNTEER`, inspect `ATTEMPT_LIMIT`, and release unclaimed reservations.
        </p>
      </div>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter by dispatch status">
        {DISPATCH_FILTERS.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-colors cursor-pointer ${
              filter === tab
                ? 'bg-[#1C2430] text-white border-[#1C2430]'
                : 'bg-white text-stone-700 border-stone-200 hover:bg-stone-50'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {errorMsg && <AlertBanner variant="error">{errorMsg}</AlertBanner>}

      {visible.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="No dispatches in this view"
          description="Allocated requests appear here after a coordinator approves an incoming match proposal."
          action={
            <Button variant="outline" onClick={() => navigate('/organisation/proposals')}>
              Go to Incoming Proposals
            </Button>
          }
        />
      ) : (
        <div className="space-y-5">
          {visible.map((req) => {
            const itemMeta = getItemTypeMeta(req.itemType)
            const deliveries = store.deliveries.filter((d) => d.requestId === req.requestId)
            const activeDelivery =
              deliveries.find((d) => d.deliveryId === req.activeDeliveryId) ?? null

            const canManualAssign =
              req.dispatchStatus === DISPATCH_STATUS.NEEDS_COORDINATOR &&
              req.assignmentBlockReason === BLOCK_REASON.NO_ELIGIBLE_VOLUNTEER &&
              req.attemptCount < MAX_ASSIGNMENT_ATTEMPTS

            const canRelease =
              req.status === REQUEST_STATUS.ALLOCATED &&
              (!activeDelivery ||
                [
                  DELIVERY_STATUS.PENDING_ACCEPTANCE,
                  DELIVERY_STATUS.EXPIRED,
                  DELIVERY_STATUS.DECLINED,
                ].includes(activeDelivery.status))

            const canCoordinatorDeliver =
              activeDelivery &&
              [DELIVERY_STATUS.ACCEPTED, DELIVERY_STATUS.IN_TRANSIT].includes(activeDelivery.status)

            const eligibleVolunteers = store.profiles.filter(
              (p) =>
                p.role === ROLES.VOLUNTEER &&
                p.region === req.region &&
                p.availability === VOLUNTEER_AVAILABILITY.AVAILABLE &&
                !p.currentAssignmentId &&
                !req.attemptedVolunteerIds.includes(p.userId)
            )

            return (
              <Card key={req.requestId}>
                <CardHeader
                  title={`${req.allocatedQuantity} × ${itemMeta.label} · ${req.region}`}
                  subtitle={`Request ${req.requestId} · Inventory ${req.allocatedInventoryId}`}
                  action={
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={req.status} />
                      <StatusBadge status={req.dispatchStatus} labelPrefix="Dispatch" />
                      {req.assignmentBlockReason && <StatusBadge status={req.assignmentBlockReason} />}
                    </div>
                  }
                />
                <CardBody className="space-y-5">
                  {/* Active offer countdown + demo expiry trigger */}
                  {activeDelivery && activeDelivery.status === DELIVERY_STATUS.PENDING_ACCEPTANCE && (
                    <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div className="flex flex-wrap items-center gap-2.5 text-xs text-amber-950">
                        <Clock className="h-4 w-4 text-[#C25E00]" aria-hidden="true" />
                        <span className="font-semibold">
                          Active Offer (Attempt {activeDelivery.attemptNumber}/3):
                        </span>
                        <CountdownBadge expiresAt={activeDelivery.expiresAt} />
                      </div>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => simulateOfferExpiry(activeDelivery.deliveryId)}
                      >
                        <TimerOff className="h-3.5 w-3.5" aria-hidden="true" />
                        Demo: Simulate 15-Min Expiry
                      </Button>
                    </div>
                  )}

                  {/* Audit Trail */}
                  <AttemptAuditTrail
                    deliveries={deliveries}
                    profiles={store.profiles}
                    attemptCount={req.attemptCount}
                    assignmentBlockReason={req.assignmentBlockReason}
                  />

                  {/* Coordinator Manual Assignment */}
                  {canManualAssign && (
                    <div className="rounded-xl border border-amber-200 bg-[#FAF8F5] p-4 space-y-3">
                      <div className="flex items-start gap-2.5">
                        <AlertTriangle className="h-4 w-4 text-[#C25E00] shrink-0 mt-0.5" aria-hidden="true" />
                        <div className="text-xs">
                          <p className="font-bold text-[#1C2430]">
                            Manual Volunteer Selection (`NO_ELIGIBLE_VOLUNTEER`)
                          </p>
                          <p className="text-stone-600 mt-0.5">
                            Select an available volunteer in <span className="font-mono">{req.region}</span> not yet tried. This uses Attempt {req.attemptCount + 1} of 3 and starts a 15-minute window without touching inventory.
                          </p>
                        </div>
                      </div>

                      {eligibleVolunteers.length === 0 ? (
                        <p className="text-xs text-stone-600">
                          No untried `AVAILABLE` volunteers currently exist in {req.region}. You can wait for a volunteer to become available or release the reservation.
                        </p>
                      ) : (
                        <div className="flex flex-col sm:flex-row gap-2.5">
                          <select
                            value={volunteerSelection[req.requestId] ?? ''}
                            onChange={(e) =>
                              setVolunteerSelection((prev) => ({
                                ...prev,
                                [req.requestId]: e.target.value,
                              }))
                            }
                            className="flex-1 rounded-xl border border-stone-300 px-3 py-2 text-sm bg-white"
                            aria-label="Choose eligible volunteer"
                          >
                            <option value="">Choose eligible volunteer in {req.region}...</option>
                            {eligibleVolunteers.map((v) => (
                              <option key={v.userId} value={v.userId}>
                                {v.displayName} ({v.userId})
                              </option>
                            ))}
                          </select>
                          <Button onClick={() => handleAssign(req)}>
                            Send Offer (Attempt {req.attemptCount + 1}/3)
                          </Button>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Bottom action bar */}
                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-stone-100 pt-3">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => navigate(`/requests/${req.requestId}`)}
                    >
                      Inspect Full Request
                    </Button>

                    <div className="flex flex-wrap items-center gap-2.5">
                      {canCoordinatorDeliver && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => completeDelivery(activeDelivery.deliveryId)}
                        >
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          Coordinator: Mark Delivered
                        </Button>
                      )}
                      {canRelease && (
                        <Button
                          size="sm"
                          variant="dangerOutline"
                          onClick={() => handleRelease(req)}
                        >
                          Release Reservation ({req.allocatedQuantity} units)
                        </Button>
                      )}
                    </div>
                  </div>
                </CardBody>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
