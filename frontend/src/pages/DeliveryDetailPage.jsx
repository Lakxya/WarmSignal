import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, ShieldAlert } from 'lucide-react'
import {
  DELIVERY_STATUS,
  MAX_ASSIGNMENT_ATTEMPTS,
  ROLES,
  getItemTypeMeta,
} from '../data/constants'
import { formatFriendlyTime } from '../data/validators'
import { useWarmSignal } from '../context/WarmSignalContext'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { CountdownBadge } from '../components/ui/CountdownBadge'
import { EmptyState } from '../components/ui/EmptyState'
import { StatusBadge } from '../components/ui/StatusBadge'

export function DeliveryDetailPage() {
  const { deliveryId } = useParams()
  const navigate = useNavigate()
  const {
    store,
    currentUser,
    acceptDelivery,
    declineDelivery,
    startDeliveryTransit,
    completeDelivery,
  } = useWarmSignal()

  const del = store.deliveries.find((d) => d.deliveryId === deliveryId)
  const parentReq = del ? store.requests.find((r) => r.requestId === del.requestId) : null

  const canView =
    del &&
    currentUser &&
    (del.volunteerId === currentUser.userId ||
      (currentUser.role === ROLES.ORGANISATION && del.organisationId === currentUser.organisationId) ||
      (currentUser.role === ROLES.REQUESTER && parentReq?.requesterId === currentUser.userId))

  if (!canView) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" size="sm" onClick={() => navigate(-1)}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back
        </Button>
        <EmptyState
          icon={ShieldAlert}
          title="Delivery not found or outside your access scope"
          description="Only the assigned volunteer, owning organisation, or owning requester may view this delivery record."
        />
      </div>
    )
  }

  const itemMeta = getItemTypeMeta(del.itemType)
  const volunteer = store.profiles.find((p) => p.userId === del.volunteerId)
  const isAssignedVolunteer =
    currentUser.role === ROLES.VOLUNTEER && del.volunteerId === currentUser.userId
  const isOrgCoordinator =
    currentUser.role === ROLES.ORGANISATION &&
    currentUser.membershipRole === 'coordinator' &&
    del.organisationId === currentUser.organisationId

  const isExpired =
    del.status === DELIVERY_STATUS.PENDING_ACCEPTANCE &&
    new Date(del.expiresAt).getTime() <= Date.now()

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={() => navigate(-1)}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back
        </Button>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-extrabold text-[#1C2430]">
              Delivery {del.deliveryId}
            </h1>
            <StatusBadge status={del.status} />
          </div>
          <p className="text-xs text-stone-500 mt-1">
            Attempt {del.attemptNumber} of {MAX_ASSIGNMENT_ATTEMPTS} · Parent Request{' '}
            <button
              type="button"
              onClick={() => navigate(`/requests/${del.requestId}`)}
              className="font-mono text-[#C25E00] hover:underline cursor-pointer"
            >
              {del.requestId}
            </button>
          </p>
        </div>
      </div>

      <Card>
        <CardHeader
          title={`${del.quantity} × ${itemMeta.label}`}
          subtitle={`Region ${del.region} · Organisation ${del.organisationId}`}
          action={
            del.status === DELIVERY_STATUS.PENDING_ACCEPTANCE ? (
              <CountdownBadge expiresAt={del.expiresAt} />
            ) : null
          }
        />
        <CardBody className="space-y-5">
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
            <div>
              <p className="text-xs font-semibold text-stone-500">Assigned Volunteer</p>
              <p className="font-semibold text-[#1C2430] mt-0.5">
                {volunteer?.displayName ?? del.volunteerId}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Inventory Source</p>
              <p className="font-mono text-xs text-stone-700 mt-0.5">{del.inventoryId}</p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Offer Created</p>
              <p className="text-xs text-stone-700 mt-0.5">{formatFriendlyTime(del.createdAt)}</p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">15-Min Expiry Deadline</p>
              <p className="font-mono text-xs text-stone-700 mt-0.5">{del.expiresAt}</p>
            </div>
            <div>
              <p className="text-xs font-semibold text-stone-500">Last Updated</p>
              <p className="text-xs text-stone-700 mt-0.5">{formatFriendlyTime(del.updatedAt)}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 border-t border-stone-100 pt-4">
            {isAssignedVolunteer && del.status === DELIVERY_STATUS.PENDING_ACCEPTANCE && (
              <>
                <Button disabled={isExpired} onClick={() => acceptDelivery(del.deliveryId)}>
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  Accept Offer
                </Button>
                <Button variant="dangerOutline" onClick={() => declineDelivery(del.deliveryId)}>
                  Decline Offer
                </Button>
              </>
            )}

            {isAssignedVolunteer && del.status === DELIVERY_STATUS.ACCEPTED && (
              <Button variant="outline" onClick={() => startDeliveryTransit(del.deliveryId)}>
                Mark In Transit
              </Button>
            )}

            {(isAssignedVolunteer || isOrgCoordinator) &&
              [DELIVERY_STATUS.ACCEPTED, DELIVERY_STATUS.IN_TRANSIT].includes(del.status) && (
                <Button variant="secondary" onClick={() => completeDelivery(del.deliveryId)}>
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  Mark Delivered
                </Button>
              )}
          </div>
        </CardBody>
      </Card>
    </div>
  )
}
