import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, Clock, PackageCheck, Truck } from 'lucide-react'
import { DELIVERY_STATUS, getItemTypeMeta } from '../../data/constants'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { CountdownBadge } from '../../components/ui/CountdownBadge'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'

export function VolunteerDashboardPage() {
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

  const myDeliveries = store.deliveries.filter((d) => d.volunteerId === currentUser.userId)
  const pendingOffers = myDeliveries.filter((d) => d.status === DELIVERY_STATUS.PENDING_ACCEPTANCE)
  const activeDeliveries = myDeliveries.filter((d) =>
    [DELIVERY_STATUS.ACCEPTED, DELIVERY_STATUS.IN_TRANSIT].includes(d.status)
  )
  const completedCount = myDeliveries.filter((d) => d.status === DELIVERY_STATUS.DELIVERED).length

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#1C2430]">Volunteer Dashboard</h1>
          <p className="text-sm text-stone-600 mt-1">
            Respond to 15-minute delivery offers in <span className="font-mono">{currentUser.region}</span> and complete assigned deliveries.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={currentUser.availability} labelPrefix="Availability" />
          <Button variant="outline" size="sm" onClick={() => navigate('/profile')}>
            Settings
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Pending Offers</p>
              <p className="text-2xl font-extrabold text-[#C25E00] mt-1 tabular-nums">{pendingOffers.length}</p>
              <p className="text-xs text-stone-500 mt-0.5">15-minute response window</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-amber-50 text-[#C25E00] flex items-center justify-center">
              <Clock className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Active Deliveries</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{activeDeliveries.length}</p>
              <p className="text-xs text-stone-500 mt-0.5">Accepted or in transit</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-indigo-50 text-indigo-700 flex items-center justify-center">
              <Truck className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Completed</p>
              <p className="text-2xl font-extrabold text-[#0F5E59] mt-1 tabular-nums">{completedCount}</p>
              <p className="text-xs text-stone-500 mt-0.5">Fulfilled hand-offs</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center">
              <PackageCheck className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Pending Offers */}
      <Card>
        <CardHeader
          title="Current Assignment & Offers"
          subtitle="You can hold at most one active offer or assignment at a time"
          action={
            <Link
              to="/volunteer/offers"
              className="text-xs font-semibold text-[#C25E00] hover:underline inline-flex items-center gap-1"
            >
              Open offers workspace
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          }
        />
        <CardBody>
          {pendingOffers.length === 0 && activeDeliveries.length === 0 ? (
            <EmptyState
              icon={Truck}
              title="No active delivery offer right now"
              description={
                currentUser.availability === 'AVAILABLE'
                  ? `You are AVAILABLE in ${currentUser.region}. New offers appear here when a coordinator approves a matching allocation.`
                  : 'Switch your availability to AVAILABLE in Profile & Settings to receive delivery offers.'
              }
              action={
                <Button variant="outline" onClick={() => navigate('/volunteer/deliveries')}>
                  View Delivery History
                </Button>
              }
            />
          ) : (
            <div className="space-y-4">
              {pendingOffers.map((del) => {
                const itemMeta = getItemTypeMeta(del.itemType)
                const isExpired = new Date(del.expiresAt).getTime() <= Date.now()
                return (
                  <div
                    key={del.deliveryId}
                    className="rounded-2xl border-2 border-amber-300 bg-amber-50/40 p-5 space-y-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-base font-bold text-[#1C2430]">
                            {del.quantity} × {itemMeta.label}
                          </span>
                          <StatusBadge status={del.status} />
                          <span className="px-2 py-0.5 rounded bg-white border border-stone-200 font-mono text-xs font-semibold">
                            Attempt {del.attemptNumber} of 3
                          </span>
                        </div>
                        <p className="text-xs text-stone-600 mt-1 font-mono">
                          Region: {del.region} · Org: {del.organisationId} · {del.deliveryId}
                        </p>
                      </div>
                      <CountdownBadge expiresAt={del.expiresAt} />
                    </div>

                    {isExpired && (
                      <AlertBanner variant="warning">
                        The 15-minute window has passed. Acceptance is blocked; awaiting expiry worker reassignment.
                      </AlertBanner>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => simulateOfferExpiry(del.deliveryId)}
                      >
                        Demo: Simulate 15-Min Expiry
                      </Button>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => navigate(`/deliveries/${del.deliveryId}`)}
                        >
                          Details
                        </Button>
                        <Button
                          size="sm"
                          variant="dangerOutline"
                          onClick={() => declineDelivery(del.deliveryId)}
                        >
                          Decline
                        </Button>
                        <Button
                          size="sm"
                          disabled={isExpired}
                          onClick={() => acceptDelivery(del.deliveryId)}
                        >
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          Accept Offer
                        </Button>
                      </div>
                    </div>
                  </div>
                )
              })}

              {activeDeliveries.map((del) => {
                const itemMeta = getItemTypeMeta(del.itemType)
                return (
                  <div
                    key={del.deliveryId}
                    className="rounded-2xl border border-teal-200 bg-teal-50/40 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-base font-bold text-[#1C2430]">
                          {del.quantity} × {itemMeta.label}
                        </span>
                        <StatusBadge status={del.status} />
                      </div>
                      <p className="text-xs text-stone-600 mt-1 font-mono">
                        {del.region} · {del.organisationId} · {del.deliveryId}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {del.status === DELIVERY_STATUS.ACCEPTED && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => startDeliveryTransit(del.deliveryId)}
                        >
                          Mark In Transit
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => completeDelivery(del.deliveryId)}
                      >
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        Mark Delivered
                      </Button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  )
}
