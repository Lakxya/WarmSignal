import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, ClipboardList, Clock, PlusCircle, Sparkles } from 'lucide-react'
import { getItemTypeMeta, REQUEST_STATUS } from '../../data/constants'
import { formatFriendlyTime } from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'

export function RequesterDashboardPage() {
  const { store, currentUser, rematchRequest, cancelRequest } = useWarmSignal()
  const navigate = useNavigate()

  const myRequests = store.requests.filter((r) => r.requesterId === currentUser.userId)
  const openCount = myRequests.filter((r) => r.status === REQUEST_STATUS.OPEN).length
  const allocatedCount = myRequests.filter((r) => r.status === REQUEST_STATUS.ALLOCATED).length
  const fulfilledCount = myRequests.filter((r) => r.status === REQUEST_STATUS.FULFILLED).length

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#1C2430]">Requester Dashboard</h1>
          <p className="text-sm text-stone-600 mt-1">
            Submit winter resource requests, monitor proposal matching, and track delivery progress.
          </p>
        </div>
        <Button onClick={() => navigate('/requester/new')} size="lg">
          <PlusCircle className="h-4 w-4" aria-hidden="true" />
          New Emergency Request
        </Button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Open Requests</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{openCount}</p>
              <p className="text-xs text-stone-500 mt-0.5">Awaiting coordinator approval</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-sky-50 text-sky-700 flex items-center justify-center">
              <ClipboardList className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Allocated & Active</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{allocatedCount}</p>
              <p className="text-xs text-stone-500 mt-0.5">Stock reserved · Dispatching</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-amber-50 text-[#C25E00] flex items-center justify-center">
              <Clock className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Fulfilled</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{fulfilledCount}</p>
              <p className="text-xs text-stone-500 mt-0.5">Completed deliveries</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Recent Requests */}
      <Card>
        <CardHeader
          title="My Recent Requests"
          subtitle="Proposals match by region and item type without reserving stock until approved"
          action={
            <Link
              to="/requester/requests"
              className="text-xs font-semibold text-[#C25E00] hover:underline inline-flex items-center gap-1"
            >
              View full history
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          }
        />
        <CardBody>
          {myRequests.length === 0 ? (
            <EmptyState
              icon={Sparkles}
              title="No emergency requests yet"
              description="Create a request for blankets, warm clothing, or food packs in your region."
              action={
                <Button onClick={() => navigate('/requester/new')}>
                  <PlusCircle className="h-4 w-4" aria-hidden="true" />
                  Create Request
                </Button>
              }
            />
          ) : (
            <div className="space-y-3">
              {myRequests.slice(0, 5).map((req) => {
                const itemMeta = getItemTypeMeta(req.itemType)
                return (
                  <div
                    key={req.requestId}
                    className="rounded-xl border border-stone-200 p-4 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:border-amber-300 transition-colors"
                  >
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-[#1C2430]">
                          {req.quantity} × {itemMeta.label}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-stone-100 text-stone-700 font-mono text-xs font-semibold">
                          {req.region}
                        </span>
                        <StatusBadge status={req.status} />
                        <StatusBadge status={req.dispatchStatus} labelPrefix="Dispatch" />
                      </div>
                      <p className="text-xs text-stone-500">
                        Match: <span className="font-semibold text-stone-700">{req.matchStatus}</span>
                        {req.proposedOrganisationId && ` · Proposed Org: ${req.proposedOrganisationId}`}
                        {req.allocatedOrganisationId && ` · Allocated Org: ${req.allocatedOrganisationId}`}
                        {' · '}Updated {formatFriendlyTime(req.updatedAt)}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {req.status === REQUEST_STATUS.OPEN && req.matchStatus === 'UNMATCHED' && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => rematchRequest(req.requestId)}
                        >
                          Re-run Match
                        </Button>
                      )}
                      {req.status === REQUEST_STATUS.OPEN && (
                        <Button
                          size="sm"
                          variant="dangerOutline"
                          onClick={() => cancelRequest(req.requestId)}
                        >
                          Cancel
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => navigate(`/requests/${req.requestId}`)}
                      >
                        Details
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
