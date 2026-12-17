import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Building2, CheckCircle2, ShieldAlert, XCircle } from 'lucide-react'
import {
  BLOCK_REASON,
  DELIVERY_STATUS,
  DISPATCH_STATUS,
  MAX_ASSIGNMENT_ATTEMPTS,
  REQUEST_STATUS,
  ROLES,
  VOLUNTEER_AVAILABILITY,
  getItemTypeMeta,
} from '../data/constants'
import { formatFriendlyTime } from '../data/validators'
import { useWarmSignal } from '../context/WarmSignalContext'
import { AlertBanner } from '../components/ui/AlertBanner'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { StatusBadge } from '../components/ui/StatusBadge'
import { AttemptAuditTrail } from '../components/workflow/AttemptAuditTrail'
import { LifecycleStepper } from '../components/workflow/LifecycleStepper'

export function RequestDetailPage() {
  const { requestId } = useParams()
  const navigate = useNavigate()
  const {
    store,
    currentUser,
    cancelRequest,
    rematchRequest,
    approveAllocation,
    dismissProposal,
    coordinatorAssignVolunteer,
    releaseAllocation,
  } = useWarmSignal()

  const [selectedVolunteerId, setSelectedVolunteerId] = useState('')
  const [actionError, setActionError] = useState('')

  const req = store.requests.find((r) => r.requestId === requestId)
  const requestDeliveries = store.deliveries.filter((d) => d.requestId === requestId)

  // Enforce documented read-visibility boundary (api.md §4)
  const canView =
    req &&
    currentUser &&
    (req.requesterId === currentUser.userId ||
      (currentUser.role === ROLES.ORGANISATION &&
        (req.proposedOrganisationId === currentUser.organisationId ||
          req.allocatedOrganisationId === currentUser.organisationId)) ||
      (currentUser.role === ROLES.VOLUNTEER &&
        requestDeliveries.some((d) => d.volunteerId === currentUser.userId)))

  if (!canView) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" size="sm" onClick={() => navigate(-1)}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back
        </Button>
        <EmptyState
          icon={ShieldAlert}
          title="Request not found or outside your access scope"
          description="Only the owning requester, proposed/allocated organisation members, or an assigned volunteer can inspect this request."
        />
      </div>
    )
  }

  const itemMeta = getItemTypeMeta(req.itemType)
  const requesterProfile = store.profiles.find((p) => p.userId === req.requesterId)
  const activeDelivery = requestDeliveries.find((d) => d.deliveryId === req.activeDeliveryId) ?? null

  const isOwningRequester =
    currentUser.role === ROLES.REQUESTER && req.requesterId === currentUser.userId
  const isProposedCoordinator =
    currentUser.role === ROLES.ORGANISATION &&
    currentUser.membershipRole === 'coordinator' &&
    req.status === REQUEST_STATUS.OPEN &&
    req.proposedOrganisationId === currentUser.organisationId
  const isAllocatedCoordinator =
    currentUser.role === ROLES.ORGANISATION &&
    currentUser.membershipRole === 'coordinator' &&
    req.allocatedOrganisationId === currentUser.organisationId

  const canRelease =
    isAllocatedCoordinator &&
    req.status === REQUEST_STATUS.ALLOCATED &&
    (!activeDelivery ||
      [
        DELIVERY_STATUS.PENDING_ACCEPTANCE,
        DELIVERY_STATUS.EXPIRED,
        DELIVERY_STATUS.DECLINED,
      ].includes(activeDelivery.status))

  const canManualAssign =
    isAllocatedCoordinator &&
    req.dispatchStatus === DISPATCH_STATUS.NEEDS_COORDINATOR &&
    req.assignmentBlockReason === BLOCK_REASON.NO_ELIGIBLE_VOLUNTEER &&
    req.attemptCount < MAX_ASSIGNMENT_ATTEMPTS

  const eligibleVolunteers = store.profiles.filter(
    (p) =>
      p.role === ROLES.VOLUNTEER &&
      p.region === req.region &&
      p.availability === VOLUNTEER_AVAILABILITY.AVAILABLE &&
      !p.currentAssignmentId &&
      !req.attemptedVolunteerIds.includes(p.userId)
  )

  const runAction = (fn) => {
    setActionError('')
    const res = fn()
    if (res && !res.ok) {
      setActionError(`${res.errorCode ? `${res.errorCode}: ` : ''}${res.message}`)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={() => navigate(-1)}>
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back
          </Button>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-extrabold text-[#1C2430]">
                {req.quantity} × {itemMeta.label}
              </h1>
              <StatusBadge status={req.status} />
              <StatusBadge status={req.dispatchStatus} labelPrefix="Dispatch" />
            </div>
            <p className="text-xs font-mono text-stone-500 mt-1 break-all">
              requestId: {req.requestId}
            </p>
          </div>
        </div>
      </div>

      {actionError && <AlertBanner variant="error">{actionError}</AlertBanner>}

      {/* Lifecycle visual */}
      <LifecycleStepper request={req} />

      {/* Metadata & Actions */}
      <div className="grid lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-7">
          <CardHeader title="Request & Allocation Details" />
          <CardBody className="grid sm:grid-cols-2 gap-4 text-sm">
            <div>
              <p className="text-xs font-semibold text-stone-500">Requester</p>
              <p className="font-semibold text-[#1C2430] mt-0.5">
                {requesterProfile?.displayName ?? req.requesterId}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Region</p>
              <p className="font-mono font-semibold text-[#1C2430] mt-0.5">{req.region}</p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Match Status</p>
              <div className="mt-1">
                <StatusBadge status={req.matchStatus} />
              </div>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Quantity (Immutable)</p>
              <p className="font-semibold text-[#1C2430] mt-0.5">
                {req.quantity} units ({itemMeta.shortLabel})
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Proposed Organisation / Inventory</p>
              <p className="font-mono text-xs text-stone-700 mt-0.5">
                {req.proposedOrganisationId
                  ? `${req.proposedOrganisationId} · ${req.proposedInventoryId}`
                  : 'None'}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Allocated Organisation / Inventory</p>
              <p className="font-mono text-xs text-stone-700 mt-0.5">
                {req.allocatedOrganisationId
                  ? `${req.allocatedOrganisationId} · ${req.allocatedInventoryId} (${req.allocatedQuantity} reserved)`
                  : 'Not yet allocated'}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Created</p>
              <p className="text-xs text-stone-700 mt-0.5">{formatFriendlyTime(req.createdAt)}</p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Last Updated</p>
              <p className="text-xs text-stone-700 mt-0.5">{formatFriendlyTime(req.updatedAt)}</p>
            </div>
          </CardBody>
        </Card>

        {/* Role-specific action panel */}
        <Card className="lg:col-span-5">
          <CardHeader
            title="Available Actions"
            subtitle="Permitted controls for your active role"
          />
          <CardBody className="space-y-4">
            {isOwningRequester && (
              <div className="space-y-3">
                {req.status === REQUEST_STATUS.OPEN && req.matchStatus === 'UNMATCHED' && (
                  <Button
                    variant="secondary"
                    className="w-full"
                    onClick={() => runAction(() => rematchRequest(req.requestId))}
                  >
                    Re-run Inventory Matcher
                  </Button>
                )}
                {req.status === REQUEST_STATUS.OPEN ? (
                  <Button
                    variant="dangerOutline"
                    className="w-full"
                    onClick={() => runAction(() => cancelRequest(req.requestId))}
                  >
                    <XCircle className="h-4 w-4" aria-hidden="true" />
                    Cancel Open Request
                  </Button>
                ) : (
                  <p className="text-xs text-stone-600">
                    Requests can only be cancelled by a requester while `OPEN`. Once allocated, only the allocated organisation coordinator may release the reservation.
                  </p>
                )}
              </div>
            )}

            {isProposedCoordinator && (
              <div className="space-y-3">
                <AlertBanner variant="info" title="Two-Step Coordinator Approval">
                  Approving executes Step 1 (atomic inventory reservation) followed separately by Step 2 (15-min volunteer offer).
                </AlertBanner>
                <Button
                  className="w-full"
                  onClick={() => runAction(() => approveAllocation(req.requestId))}
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  Approve Allocation ({req.quantity} units)
                </Button>
                <Button
                  variant="outline"
                  className="w-full"
                  onClick={() => runAction(() => dismissProposal(req.requestId))}
                >
                  Dismiss Proposal & Re-match
                </Button>
              </div>
            )}

            {canManualAssign && (
              <div className="space-y-3 border-t border-stone-100 pt-3">
                <p className="text-xs font-bold text-[#1C2430]">
                  Coordinator Manual Assignment (`NO_ELIGIBLE_VOLUNTEER`)
                </p>
                {eligibleVolunteers.length === 0 ? (
                  <p className="text-xs text-stone-600">
                    No eligible `AVAILABLE` volunteers in <span className="font-mono">{req.region}</span> remain untried. You may release the reservation below.
                  </p>
                ) : (
                  <>
                    <select
                      value={selectedVolunteerId}
                      onChange={(e) => setSelectedVolunteerId(e.target.value)}
                      className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm bg-white"
                      aria-label="Choose eligible volunteer"
                    >
                      <option value="">Select volunteer in {req.region}...</option>
                      {eligibleVolunteers.map((v) => (
                        <option key={v.userId} value={v.userId}>
                          {v.displayName} ({v.userId})
                        </option>
                      ))}
                    </select>
                    <Button
                      className="w-full"
                      disabled={!selectedVolunteerId}
                      onClick={() =>
                        runAction(() => coordinatorAssignVolunteer(req.requestId, selectedVolunteerId))
                      }
                    >
                      Send Offer (Attempt {req.attemptCount + 1} of {MAX_ASSIGNMENT_ATTEMPTS})
                    </Button>
                  </>
                )}
              </div>
            )}

            {canRelease && (
              <div className="space-y-2 border-t border-stone-100 pt-3">
                <Button
                  variant="dangerOutline"
                  className="w-full"
                  onClick={() => runAction(() => releaseAllocation(req.requestId))}
                >
                  Release Reservation & Return {req.allocatedQuantity} Units
                </Button>
                <p className="text-[11px] text-stone-500">
                  Returns reserved stock to available inventory and cancels the request. Allowed before a volunteer accepts.
                </p>
              </div>
            )}

            {!isOwningRequester && !isProposedCoordinator && !canManualAssign && !canRelease && (
              <div className="flex items-start gap-2.5 text-xs text-stone-500">
                <Building2 className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                <p>No pending state transitions are required from your role right now.</p>
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Audit Trail */}
      <Card>
        <CardBody>
          <AttemptAuditTrail
            deliveries={requestDeliveries}
            profiles={store.profiles}
            attemptCount={req.attemptCount}
            assignmentBlockReason={req.assignmentBlockReason}
          />
        </CardBody>
      </Card>
    </div>
  )
}
