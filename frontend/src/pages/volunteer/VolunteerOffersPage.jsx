import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, Clock, Truck, XCircle } from 'lucide-react'
import { DELIVERY_STATUS, MAX_ASSIGNMENT_ATTEMPTS, getItemTypeMeta } from '../../data/constants'
import { formatFriendlyTime } from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { CountdownBadge } from '../../components/ui/CountdownBadge'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'

export function VolunteerOffersPage() {
  const {
    store,
    currentUser,
    acceptDelivery,
    declineDelivery,
    startDeliveryTransit,
    completeDelivery,
    simulateOfferExpiry,
  } = useWarmSignal()
  const navigate = useNavigate()
  const [errorMsg, setErrorMsg] = useState('')

  const activeList = store.deliveries.filter(
    (d) =>
      d.volunteerId === currentUser.userId &&
      [
        DELIVERY_STATUS.PENDING_ACCEPTANCE,
        DELIVERY_STATUS.ACCEPTED,
        DELIVERY_STATUS.IN_TRANSIT,
      ].includes(d.status)
  )

  const handleAction = (fn) => {
    setErrorMsg('')
    const res = fn()
    if (res && !res.ok) {
      setErrorMsg(`${res.errorCode ? `${res.errorCode}: ` : ''}${res.message}`)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#1C2430]">Available Delivery Offers & Active Work</h1>
        <p className="text-sm text-stone-600 mt-1">
          Accept offers within 15 minutes. Declining or letting an offer expire triggers automatic reassignment (up to 3 total attempts) without changing reserved stock.
        </p>
      </div>

      {errorMsg && <AlertBanner variant="error">{errorMsg}</AlertBanner>}

      {activeList.length === 0 ? (
        <EmptyState
          icon={Truck}
          title="No pending delivery offers"
          description="You currently have no PENDING_ACCEPTANCE or active assignments. Check your availability in Profile & Settings or review past deliveries."
          action={
            <Button variant="outline" onClick={() => navigate('/volunteer/deliveries')}>
              View Delivery History
            </Button>
          }
        />
      ) : (
        <div className="space-y-4">
          {activeList.map((del) => {
            const itemMeta = getItemTypeMeta(del.itemType)
            const isPending = del.status === DELIVERY_STATUS.PENDING_ACCEPTANCE
            const isExpired = isPending && new Date(del.expiresAt).getTime() <= Date.now()

            return (
              <Card key={del.deliveryId}>
                <CardHeader
                  title={`${del.quantity} × ${itemMeta.label}`}
                  subtitle={`Attempt ${del.attemptNumber} of ${MAX_ASSIGNMENT_ATTEMPTS} · Organisation ${del.organisationId}`}
                  action={
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-stone-100 font-mono text-xs font-semibold">
                        {del.region}
                      </span>
                      <StatusBadge status={del.status} />
                    </div>
                  }
                />
                <CardBody className="space-y-4">
                  <div className="grid sm:grid-cols-3 gap-4 text-xs bg-[#FAF8F5] rounded-xl p-3.5 border border-stone-200/80">
                    <div>
                      <p className="text-stone-500 font-semibold">Delivery ID</p>
                      <p className="font-mono text-[#1C2430] mt-0.5">{del.deliveryId}</p>
                    </div>
                    <div>
                      <p className="text-stone-500 font-semibold">Offered At</p>
                      <p className="text-[#1C2430] mt-0.5">{formatFriendlyTime(del.createdAt)}</p>
                    </div>
                    <div>
                      <p className="text-stone-500 font-semibold">15-Min Deadline</p>
                      <div className="mt-0.5">
                        {isPending ? (
                          <CountdownBadge expiresAt={del.expiresAt} />
                        ) : (
                          <span className="text-stone-700 font-mono">Accepted before deadline</span>
                        )}
                      </div>
                    </div>
                  </div>

                  {isPending && (
                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <div className="flex items-center gap-2">
                        <Clock className="h-4 w-4 text-stone-400" aria-hidden="true" />
                        <button
                          type="button"
                          onClick={() => handleAction(() => simulateOfferExpiry(del.deliveryId))}
                          className="text-xs font-semibold text-amber-800 hover:underline cursor-pointer"
                        >
                          Demo: Simulate 15-min timeout
                        </button>
                      </div>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => navigate(`/deliveries/${del.deliveryId}`)}
                        >
                          Inspect Details
                        </Button>
                        <Button
                          size="sm"
                          variant="dangerOutline"
                          onClick={() => handleAction(() => declineDelivery(del.deliveryId))}
                        >
                          <XCircle className="h-4 w-4" aria-hidden="true" />
                          Decline Offer
                        </Button>
                        <Button
                          size="sm"
                          disabled={isExpired}
                          onClick={() => handleAction(() => acceptDelivery(del.deliveryId))}
                        >
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          Accept Offer
                        </Button>
                      </div>
                    </div>
                  )}

                  {!isPending && (
                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => navigate(`/deliveries/${del.deliveryId}`)}
                      >
                        Inspect Details
                      </Button>
                      <div className="flex flex-wrap items-center gap-2.5">
                        {del.status === DELIVERY_STATUS.ACCEPTED && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleAction(() => startDeliveryTransit(del.deliveryId))}
                          >
                            Start Transit (Optional)
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleAction(() => completeDelivery(del.deliveryId))}
                        >
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          Mark Delivered
                        </Button>
                      </div>
                    </div>
                  )}
                </CardBody>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
